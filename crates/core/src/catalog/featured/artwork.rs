use crate::{Actor, Artwork, Catalog, Error, Result, catalog::covers::service_cover};
use hito_plugin_sdk::{ArtworkEntity, ArtworkRequest, Capability};

impl Catalog {
    #[tracing::instrument(level = "debug", skip_all, err(Debug), fields(account_id = actor.id()))]
    pub async fn featured_artwork(
        &self,
        actor: &Actor,
        installation: &str,
        revision: i64,
        artwork: &str,
    ) -> Result<Artwork> {
        let request = ArtworkRequest {
            entity: ArtworkEntity::Featured,
            provider_id: artwork.into(),
        };
        request
            .validate()
            .map_err(|_| Error::Invalid("Use a valid featured artwork identity".into()))?;
        actor.check_session(&self.store).await?;
        let operation = self
            .plugins
            .operation(
                actor,
                installation,
                revision,
                &[Capability::Featured, Capability::Artwork],
            )
            .await?;
        if !self.automatic_service_contact_allowed(actor).await? {
            return Err(Error::NotFound);
        }
        service_cover(
            &operation,
            &request,
            &self.featured_covers,
            installation,
            revision,
        )
        .await
    }
}
