package app.hito.kit.queue

import app.hito.kit.api.HitoAPI
import app.hito.kit.library.Track
import app.hito.kit.playback.KeyValueStore
import app.hito.kit.plugins.Plugins
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

class SimilarSongs(
    private val api: HitoAPI,
    private val seed: String
) {
    @Serializable
    internal data class ServiceTrack(
        @SerialName("installation_id") val installationId: String,
        @SerialName("installation_revision") val installationRevision: Int,
        @SerialName("provider_recording_id") val providerRecordingId: String
    )

    @Serializable
    internal data class Radio(
        val tracks: List<Track>,
        @SerialName("service_tracks") val serviceTracks: List<ServiceTrack>
    )

    @Serializable
    internal data class Start(val heard: List<String>)

    private var heard: List<String> = listOf(seed)
    private var services: List<ServiceTrack> = emptyList()

    suspend fun next(): List<Track> {
        fromServices()?.let { return listOf(it) }
        val radio = try {
            api.post<Start, Radio>(listOf("api", "v1", "recordings", seed, "radio"), Start(heard))
        } catch (problem: HitoAPI.Problem.Refused) {
            if (problem.status == 404 || problem.status == 405) return emptyList()
            throw problem
        }
        services = radio.serviceTracks
        if (radio.tracks.isNotEmpty()) {
            keep(radio.tracks)
            return radio.tracks
        }
        return listOfNotNull(fromServices())
    }

    private suspend fun fromServices(): Track? {
        var failures = 0
        var busy = 0
        while (services.isNotEmpty()) {
            val found = services.first()
            services = services.drop(1)
            try {
                val track = Plugins(api).adopt(
                    found.installationId,
                    revision = found.installationRevision,
                    result = found.providerRecordingId
                )
                failures = 0
                if (track.available && track.id !in heard) {
                    keep(listOf(track))
                    return track
                }
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                if (error is HitoAPI.Problem.ProviderBusy && busy < BUSY_WAITS) {
                    services = listOf(found) + services
                    busy += 1
                    delay(BUSY_WAIT_MS)
                    continue
                }
                failures += 1
                if (error is HitoAPI.Problem.SignedOut || error is HitoAPI.Problem.Locked || failures >= FAILURES_IN_A_ROW) {
                    throw error
                }
            }
        }
        return null
    }

    private fun keep(tracks: List<Track>) {
        heard = (heard + tracks.map { it.id }).takeLast(REMEMBERED)
    }

    companion object {
        const val LOOKAHEAD: Int = 3
        private const val REMEMBERED = 400
        private const val FAILURES_IN_A_ROW = 3
        private const val BUSY_WAITS = 10
        private const val BUSY_WAIT_MS = 3_000L

        private fun key(account: String): String = "app.hito.similar-songs.$account"

        fun enabled(store: KeyValueStore, account: String): Boolean =
            store.getString(key(account)) != "off"

        fun setEnabled(on: Boolean, store: KeyValueStore, account: String) {
            store.putString(key(account), if (on) "on" else "off")
        }

        fun clearPreference(store: KeyValueStore, account: String) {
            store.remove(key(account))
        }
    }
}
