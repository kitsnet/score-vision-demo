// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

use async_trait::async_trait;
use opensovd_core::{App, Component, DataError, Topology};
use opensovd_models::data::DataCategory;
use opensovd_providers::data::{DataProviderBuilder, ReadableDataResource};
use opensovd_server::Server;
use schemars::JsonSchema;
use serde::Serialize;
use std::ffi::{c_char, c_void, CString};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::DirBuilderExt;
use std::path::PathBuf;
use std::time::Duration;
use tokio::net::UnixListener;
use tokio::sync::watch;

// Matches Snapshot in reading.h. No LoLa pointers cross this boundary.
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Snapshot {
    camera_epoch: u64,
    camera_sequence: u64,
    camera_age_ms: u64,
    estimator_epoch: u64,
    pose_sequence: u64,
    pose_age_ms: u64,
    inference_us: u64,
}

extern "C" {
    fn pipeline_open(manifest: *const c_char) -> *mut c_void;
    fn pipeline_poll(subscriber: *mut c_void) -> Snapshot;
    fn pipeline_close(subscriber: *mut c_void);
}

struct Subscriber(*mut c_void);

impl Drop for Subscriber {
    fn drop(&mut self) {
        // The current-thread runtime owns the only handle. All polls have returned.
        unsafe { pipeline_close(self.0) };
    }
}

#[derive(Serialize, JsonSchema)]
struct Camera {
    /// Camera process epoch, encoded as a decimal string.
    epoch: String,
    sequence: String,
    /// Time since capture at the last poll.
    age_ms: u64,
}

#[derive(Serialize, JsonSchema)]
struct Pose {
    estimator_epoch: String,
    /// Source frame sequence within the current camera epoch.
    sequence: String,
    /// Time since source capture at the last poll.
    age_ms: u64,
    inference_us: u64,
}

#[derive(Serialize, JsonSchema)]
struct PipelineStatus {
    /// Null without a valid frame less than one second old.
    camera: Option<Camera>,
    /// Null without a fresh result for the current camera stream.
    pose: Option<Pose>,
}

struct Current(watch::Receiver<Snapshot>);

#[async_trait]
impl ReadableDataResource for Current {
    type Value = PipelineStatus;

    async fn read(&self) -> Result<PipelineStatus, DataError> {
        let s = *self.0.borrow();
        // Keep 64-bit identifiers lossless for clients using JavaScript numbers.
        Ok(PipelineStatus {
            camera: (s.camera_epoch != 0).then(|| Camera {
                epoch: s.camera_epoch.to_string(),
                sequence: s.camera_sequence.to_string(),
                age_ms: s.camera_age_ms,
            }),
            pose: (s.estimator_epoch != 0).then(|| Pose {
                estimator_epoch: s.estimator_epoch.to_string(),
                sequence: s.pose_sequence.to_string(),
                age_ms: s.pose_age_ms,
                inference_us: s.inference_us,
            }),
        })
    }
}

struct SocketDirectory(PathBuf);

impl Drop for SocketDirectory {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(self.0.join("vision.sock"));
        let _ = std::fs::remove_dir(&self.0);
    }
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args_os().skip(1);
    let (Some(manifest), Some(directory), None) = (args.next(), args.next(), args.next()) else {
        return Err("usage: sovd_gateway <manifest.json> <new-socket-directory>".into());
    };
    let manifest = CString::new(manifest.as_bytes())?;
    let (tx, rx) = watch::channel(Snapshot::default());
    let provider = DataProviderBuilder::new()
        .read_data(
            "pipeline.status",
            "Latest vision samples",
            &DataCategory::CurrentData,
            Current(rx),
        )
        .build()?;
    let topology = Topology::new();
    {
        let mut registry = topology.write().await;
        registry.add_component(Component::new("vision-demo", "Vision Demo"));
        registry.add_app(
            App::new("vision", "Vision")
                .with_component_id("vision-demo")
                .with_data_provider(provider),
        );
    }

    // C++ copies the manifest path during initialization. Only this task polls.
    let subscriber = Subscriber(unsafe { pipeline_open(manifest.as_ptr()) });

    // Only the local user may connect. Never reuse an existing directory.
    std::fs::DirBuilder::new().mode(0o700).create(&directory)?;
    let directory = SocketDirectory(directory.into());
    let listener = UnixListener::bind(directory.0.join("vision.sock"))?;
    let server = Server::builder()
        .base_uri("/sovd")?
        .listener(listener)
        .topology(topology)
        .build()?;

    let mut interval = tokio::time::interval(Duration::from_millis(20));
    interval.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Skip);
    let serve = server.serve();
    tokio::pin!(serve);
    loop {
        tokio::select! {
            result = &mut serve => return Ok(result?),
            _ = interval.tick() => {
                tx.send_replace(unsafe { pipeline_poll(subscriber.0) });
            }
        }
    }
}
