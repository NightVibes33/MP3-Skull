import Foundation

let fm = FileManager.default
let root = MP3Import.workspace()
try fm.createDirectory(at: root, withIntermediateDirectories: true)
defer { try? fm.removeItem(at: root) }
let one = try MP3Import.stage(Data([1]), named: "song.mp3", in: root)
let two = try MP3Import.stage(Data([2]), named: "song.mp3", in: root)
precondition(one != two && one.lastPathComponent == "song.mp3")
precondition(fm.contents(atPath: one.path) == Data([1]))
precondition(fm.contents(atPath: two.path) == Data([2]))
for invalid in ["", ".", "..", "../escape.mp3", "/path.mp3"] {
    precondition((try? MP3Import.stage(Data([3]), named: invalid, in: root)) == nil)
}
precondition((try? MP3Import.stage(Data(), named: "empty.mp3", in: root)) == nil)
for duration: Double in [.nan, .infinity, -.infinity, -1, 1e30] {
    precondition(MP3Import.milliseconds(duration) == nil)
}
precondition(MP3Import.milliseconds(2.25) == 2250)
let legacy = root.appendingPathComponent("legacy", isDirectory: true)
let target = root.appendingPathComponent("target", isDirectory: true)
try fm.createDirectory(at: legacy, withIntermediateDirectories: true)
let old = legacy.appendingPathComponent("Mix.m3u8")
let current = target.appendingPathComponent("Mix.m3u8")
try Data([1]).write(to: old)
MP3Import.migratePlaylists(from: legacy, to: target)
precondition(fm.fileExists(atPath: old.path))
try fm.createDirectory(at: target, withIntermediateDirectories: true)
try Data([2]).write(to: current)
try Data([3]).write(to: legacy.appendingPathComponent("notes.txt"))
for _ in 0..<2 { MP3Import.migratePlaylists(from: legacy, to: target) }
let files = try fm.contentsOfDirectory(atPath: target.path)
precondition(files.count == 2)
precondition(fm.contents(atPath: current.path) == Data([2]))
precondition(fm.contents(atPath: target.appendingPathComponent("Mix (recovered 1).m3u8").path) == Data([1]))
precondition(fm.fileExists(atPath: legacy.appendingPathComponent("notes.txt").path))
print("PASS: duplicate filenames, invalid inputs, durations, backup conflict and failed migration")

for fault in 0...4 {
    var state = ["library": "old", "wal": "changes", "shm": "index", "staged": "new"]
    let original = state
    var step = 0
    let result = MP3Import.activate(staged: "staged", live: "library", sidecars: ["wal", "shm"], move: { from, to in
        step += 1
        guard step != fault, let value = state.removeValue(forKey: from) else { return false }
        state[to] = value
        return true
    }, remove: { path in state.removeValue(forKey: path) })
    if fault == 0 {
        precondition(result && state == ["library": "new"])
    } else {
        precondition(!result && state == original)
    }
}
precondition(!MP3Import.ownsCopy(root.appendingPathComponent("song.mp3")))
precondition(MP3Import.supports(URL(fileURLWithPath: "Song.MP3")))
precondition(!MP3Import.supports(URL(fileURLWithPath: "cover.jpg")))
print("PASS: database activation, rollback at every rename, file ownership and formats")


let gate = MP3TransferGate()
var completions = [Bool]()
let finish = gate.begin { completions.append($0) }!
precondition(gate.begin { _ in fatalError() } == nil)
finish(true)
let retry = gate.begin { completions.append($0) }!
finish(false)
retry(false)
precondition(completions == [true, false])
print("PASS: transfer exclusion and once-only completion")

var health = MP3HeartbeatHealth()
for _ in 0..<120 {
    precondition(!health.lostConnection(busy: true) { fatalError() })
    precondition(!health.lostConnection(busy: false) { true })
}
for _ in 0..<120 { precondition(!health.lostConnection(busy: false) { true }) }
health.received() // Start the outage immediately after a successful heartbeat.
for _ in 0..<11 { precondition(!health.lostConnection(busy: false) { false }) }
precondition(health.lostConnection(busy: false) { false })
health.received()
precondition(!health.lostConnection(busy: false) { false })
print("PASS: active transfers, reachable file service, sustained failure and recovery")
