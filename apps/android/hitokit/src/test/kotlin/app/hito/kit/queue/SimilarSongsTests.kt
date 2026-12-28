package app.hito.kit.queue

import app.hito.kit.FakeServer
import app.hito.kit.api.HitoAPI
import app.hito.kit.connection.ServerAddressInput
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test

class SimilarSongsTests {
    private val address = ServerAddressInput.parse("http://192.168.1.20:8080").candidates[0]

    private fun recording(id: String): String =
        """{"id":"$id","library_id":"l1","title":"Song $id","inherited_title":"Song","inherited_artist":"Band","artist":"Band","duration_ms":200000,"available":true,"plays_from_services":false,"liked":false,"album":null,"release_id":null}"""

    private fun songs(fake: FakeServer): SimilarSongs =
        SimilarSongs(HitoAPI(address = address, token = "session-token-1", client = fake.client), seed = "r1")

    @Test
    fun libraryTracksComeAsOneBatch() = runTest {
        val fake = FakeServer(
            routes = mapOf(
                "POST /api/v1/recordings/r1/radio" to FakeServer.Answer.Json(
                    200,
                    """{"tracks":[${recording("r2")},${recording("r3")}],"service_tracks":[]}"""
                )
            )
        )
        assertEquals(listOf("r2", "r3"), songs(fake).next().map { it.id })
    }

    @Test
    fun serviceTracksAreSavedOneAtATimeAsTheyAreNeeded() = runTest {
        val fake = FakeServer(
            routes = mapOf(
                "POST /api/v1/recordings/r1/radio" to FakeServer.Answer.Json(
                    200,
                    """{"tracks":[],"service_tracks":[{"installation_id":"p1","installation_revision":2,"provider_recording_id":"a"},{"installation_id":"p1","installation_revision":2,"provider_recording_id":"b"}]}"""
                ),
                "POST /api/v1/plugins/p1/recordings" to FakeServer.Answer.Json(200, recording("s1"))
            )
        )
        assertEquals(listOf("s1"), songs(fake).next().map { it.id })
    }

    @Test
    fun aBusyServiceIsAskedAgainForTheSameSong() = runTest {
        val busy = FakeServer.Answer.Json(409, """{"error":"Busy","code":"provider_busy"}""")
        val fake = FakeServer(
            routes = mapOf(
                "POST /api/v1/recordings/r1/radio" to FakeServer.Answer.Json(
                    200,
                    """{"tracks":[],"service_tracks":[{"installation_id":"p1","installation_revision":2,"provider_recording_id":"a"}]}"""
                ),
                "POST /api/v1/plugins/p1/recordings" to FakeServer.Answer.Sequence(
                    listOf(busy, busy, busy, busy, FakeServer.Answer.Json(200, recording("s1")))
                )
            )
        )
        assertEquals(listOf("s1"), songs(fake).next().map { it.id })
    }

    @Test
    fun aServerWithoutSimilarSongsEndsTheQueueQuietly() = runTest {
        val fake = FakeServer(
            routes = mapOf(
                "POST /api/v1/recordings/r1/radio" to FakeServer.Answer.Json(404, """{"error":"Not found"}""")
            )
        )
        assertEquals(emptyList<String>(), songs(fake).next().map { it.id })
    }
}
