use crate::Artwork;
use std::{
    collections::HashMap,
    sync::{Arc, Mutex},
};

const ARTWORK_BYTES: usize = 16 * 1024 * 1024;

#[derive(Clone, Default)]
pub(crate) struct CoverCache(Arc<Mutex<Covers>>);

#[derive(Default)]
struct Covers {
    held: HashMap<(String, i64, String), Cover>,
    bytes: usize,
    clock: u64,
}

struct Cover {
    content_type: &'static str,
    bytes: Arc<Vec<u8>>,
    used: u64,
}

impl CoverCache {
    pub(super) fn get(
        &self,
        installation: &str,
        revision: i64,
        artwork: &str,
    ) -> Option<Artwork> {
        let mut covers = self.0.lock().ok()?;
        covers.clock += 1;
        let clock = covers.clock;
        let cover =
            covers
                .held
                .get_mut(&(installation.to_owned(), revision, artwork.to_owned()))?;
        cover.used = clock;
        Some(Artwork {
            content_type: cover.content_type,
            bytes: cover.bytes.as_ref().clone(),
        })
    }

    pub(super) fn keep(
        &self,
        installation: &str,
        revision: i64,
        artwork: &str,
        content_type: &'static str,
        bytes: &[u8],
    ) {
        if bytes.len() > ARTWORK_BYTES {
            return;
        }
        let Ok(mut covers) = self.0.lock() else {
            return;
        };
        let key = (installation.to_owned(), revision, artwork.to_owned());
        if let Some(old) = covers.held.remove(&key) {
            covers.bytes -= old.bytes.len();
        }
        while covers.bytes + bytes.len() > ARTWORK_BYTES {
            let Some(oldest) = covers
                .held
                .iter()
                .min_by_key(|(_, cover)| cover.used)
                .map(|(key, _)| key.clone())
            else {
                break;
            };
            if let Some(old) = covers.held.remove(&oldest) {
                covers.bytes -= old.bytes.len();
            }
        }
        covers.clock += 1;
        let used = covers.clock;
        covers.bytes += bytes.len();
        covers.held.insert(
            key,
            Cover {
                content_type,
                bytes: Arc::new(bytes.to_vec()),
                used,
            },
        );
    }
}
