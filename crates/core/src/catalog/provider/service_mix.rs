use super::{Catalog, resolution::search_connections, search::ProviderSearch};
use crate::{Actor, Error, Result};
use hito_plugin_sdk::ProviderRecording;
use tokio::time::{Instant, timeout_at};

const RESULTS_PER_QUERY: u16 = 20;
const SHORTEST_SONG_MS: u64 = 60_000;
const LONGEST_SONG_MS: u64 = 720_000;

pub(crate) struct ServiceTrack {
    pub(crate) installation_id: String,
    pub(crate) installation_revision: i64,
    pub(crate) details: ProviderRecording,
}

impl Catalog {
    pub(crate) async fn songs_from_services(
        &self,
        actor: &Actor,
        queries: &[String],
        heard: &str,
        deadline: Instant,
    ) -> Result<Vec<ServiceTrack>> {
        for connection in search_connections(self, actor).await? {
            let known: Vec<String> = sqlx::query_scalar(
                "SELECT provider_recording_id FROM provider_items WHERE installation_id = ? AND retired = 0
                    AND recording_id IN (SELECT value FROM json_each(?))",
            )
            .bind(&connection.id)
            .bind(heard)
            .fetch_all(&self.store.pool)
            .await?;
            let mut found = Vec::new();
            for query in queries {
                let search = self.search_provider(
                    actor,
                    &connection.id,
                    ProviderSearch {
                        installation_revision: connection.revision,
                        query: query.clone(),
                        cursor: None,
                        limit: RESULTS_PER_QUERY,
                    },
                );
                let items = match timeout_at(deadline, search).await {
                    Err(_) => return Ok(found),
                    Ok(Ok(page)) => page.items,
                    Ok(Err(Error::Unauthorized)) => return Err(Error::Unauthorized),
                    Ok(Err(error)) => {
                        tracing::debug!(
                            event = "similar_service_search_failed",
                            error_kind = error.code(),
                            "Similar song service search failed"
                        );
                        break;
                    }
                };
                found.extend(
                    items
                        .into_iter()
                        .filter(|item| {
                            song_length(item.duration_ms) && !known.contains(&item.id)
                        })
                        .map(|details| ServiceTrack {
                            installation_id: connection.id.clone(),
                            installation_revision: connection.revision,
                            details,
                        }),
                );
            }
            if !found.is_empty() {
                return Ok(found);
            }
        }
        Ok(Vec::new())
    }
}

fn song_length(duration_ms: Option<u64>) -> bool {
    duration_ms.is_none_or(|duration| (SHORTEST_SONG_MS..=LONGEST_SONG_MS).contains(&duration))
}

#[cfg(test)]
mod tests {
    use super::song_length;

    #[test]
    fn long_mixes_and_short_clips_are_not_songs() {
        assert!(song_length(None));
        assert!(song_length(Some(200_000)));
        assert!(!song_length(Some(20_000)));
        assert!(!song_length(Some(3_600_000)));
    }
}
