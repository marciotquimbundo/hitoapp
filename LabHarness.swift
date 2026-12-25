import AVFoundation
import HitoKit
import SwiftUI

@MainActor
enum LabHarness {
    static var scenario: String? { ProcessInfo.processInfo.environment["HITO_LAB"] }

    static func run() async {
        guard let scenario else { return }
        let address = try! ServerAddressInput(parsing: "http://127.0.0.1:8099").candidates[0]
        let api = HitoAPI(address: address, token: "lab-token")
        let player = Player(api: api, account: "lab-\(UUID().uuidString)", artworkCache: ArtworkCache())
        let run = UUID().uuidString.prefix(8)
        let tracks = ["a", "b"].map { name in
            Track(id: "\(scenario)-\(run)-\(name)", title: "Fixture \(name)", artist: "Fixture", album: nil, releaseId: nil, durationMs: 50_000, available: true, playsFromServices: true, liked: false)
        }
        let engine = Mirror(reflecting: player).children.first { $0.label == "engine" }!.value as! AVQueuePlayer
        player.play(tracks, at: 0, from: "Lab")
        var last = -1.0
        var heardFirst: ContinuousClock.Instant?
        var scrubbed = false
        var notices: [String] = []
        let started = ContinuousClock.now
        while ContinuousClock.now - started < .seconds(110) {
            try? await Task.sleep(for: .milliseconds(10))
            let now = ContinuousClock.now
            let time = engine.currentTime().seconds
            let onSecond = player.queue.current?.id == tracks[1].id
            if let notice = player.notice, notices.last != notice { notices.append(notice) }
            if !onSecond {
                if engine.timeControlStatus == .playing, time > last { heardFirst = now }
                last = time
                if scenario == "scrub", !scrubbed, time > 1 {
                    scrubbed = true
                    player.seek(to: 44)
                }
            } else if engine.timeControlStatus == .playing, time > 0.02, time < 40, let heardFirst {
                let gap = now - heardFirst
                let ms = Int(gap / .milliseconds(1)) - Int(time * 1000)
                print("LAB {\"scenario\":\"\(scenario)\",\"run\":\"\(run)\",\"gap_ms\":\(ms),\"source\":\"\(player.sourceLabel ?? "none")\",\"notices\":\(notices.count),\"last_a\":\(String(format: "%.2f", last))}")
                fflush(stdout)
                player.stop()
                try? await Task.sleep(for: .milliseconds(500))
                exit(0)
            }
        }
        print("LAB {\"scenario\":\"\(scenario)\",\"run\":\"\(run)\",\"gap_ms\":null,\"state\":\"\(player.state)\",\"last_a\":\(last),\"rate\":\(engine.rate)}")
        fflush(stdout)
        exit(1)
    }
}
