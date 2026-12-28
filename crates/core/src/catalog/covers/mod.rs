mod cache;
mod image;

pub(crate) use cache::CoverCache;

use crate::{Actor, Artwork, Catalog, Error, Result, plugins::Operation};
use hito_plugin_sdk::{ArtworkEntity, ArtworkRequest, Capability};
use std::time::Duration;

const ATTEMPTS: usize = 20;
const BUSY_PAUSE: Duration = Duration::from_millis(150);
const TURN_WAIT: Duration = Duration::from_secs(15);

impl Catalog {
    #[tracing::instrument(level = "debug", skip_all, err(Debug), fields(account_id = actor.id()))]
    pub async fn result_artwork(
        &self,
        actor: &Actor,
        installation: &str,
        revision: i64,
        recording: &str,
    ) -> Result<Artwork> {
        let request = ArtworkRequest {
            entity: ArtworkEntity::Recording,
            provider_id: recording.into(),
        };
        request
            .validate()
            .map_err(|_| Error::Invalid("Use a valid recording identity".into()))?;
        actor.check_session(&self.store).await?;
        let operation = self
            .plugins
            .operation(
                actor,
                installation,
                revision,
                &[Capability::Search, Capability::Artwork],
            )
            .await?;
        if let Some(cover) = self.result_covers.get(installation, revision, recording) {
            return Ok(cover);
        }
        let _turn = self
            .result_cover_turns
            .enter_within(actor.id(), TURN_WAIT)
            .await?;
        service_cover(
            &operation,
            &request,
            &self.result_covers,
            installation,
            revision,
        )
        .await
    }
}

pub(super) async fn service_cover(
    operation: &Operation,
    request: &ArtworkRequest,
    covers: &CoverCache,
    installation: &str,
    revision: i64,
) -> Result<Artwork> {
    let id = &request.provider_id;
    for _ in 0..ATTEMPTS {
        if let Some(cover) = covers.get(installation, revision, id) {
            return Ok(cover);
        }
        if let Some(found) = operation.artwork(request).await? {
            operation.check_current().await?;
            if !image::usable(&found.bytes, found.content_type) {
                return Err(Error::Upstream("The provider returned an invalid image"));
            }
            covers.keep(installation, revision, id, found.content_type, &found.bytes);
            return Ok(Artwork {
                content_type: found.content_type,
                bytes: found.bytes,
            });
        }
        tokio::time::sleep(BUSY_PAUSE).await;
    }
    Err(Error::ProviderBusy("Artwork requests are busy. Try again."))
}
