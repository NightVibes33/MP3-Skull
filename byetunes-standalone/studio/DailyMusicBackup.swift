import Foundation
import BackgroundTasks

@MainActor
enum DailyMusicBackup {
    static let identifier = "com.nightvibes33.mp3skull.libraryBackup"

    static func register() {
        BGTaskScheduler.shared.register(forTaskWithIdentifier: identifier, using: .main) { task in
            Task { @MainActor in
                let job = BackupJob(task)
                job.run()
            }
        }
    }

    static func schedule() {
        BGTaskScheduler.shared.cancel(taskRequestWithIdentifier: identifier)
        guard UserDefaults.standard.bool(forKey: "dailyMusicBackup") else { return }
        let request = BGProcessingTaskRequest(identifier: identifier)
        request.requiresNetworkConnectivity = true
        let last = UserDefaults.standard.object(forKey: "lastDailyMusicBackup") as? Date
        if let last, Calendar.current.isDateInToday(last) {
            request.earliestBeginDate = Calendar.current.date(byAdding: .day, value: 1, to: Calendar.current.startOfDay(for: last))
        } else {
            request.earliestBeginDate = Date().addingTimeInterval(900)
        }
        do { try BGTaskScheduler.shared.submit(request) }
        catch { Logger.shared.log("[Backup] Scheduling failed: \(error.localizedDescription)") }
    }

    @MainActor private final class BackupJob {
        private var task: BGTask?
        init(_ task: BGTask) { self.task = task }
        func finish(_ success: Bool) {
            guard let task else { return }
            self.task = nil
            task.expirationHandler = nil
            DailyMusicBackup.schedule()
            task.setTaskCompleted(success: success)
        }
        func run() {
            task?.expirationHandler = { Task { @MainActor in self.finish(false) } }
            let manager = DeviceManager.shared
            guard UserDefaults.standard.bool(forKey: "dailyMusicBackup") else { finish(true); return }
            guard manager.hasValidExpectedPairingFile else { finish(false); return }
            manager.startHeartbeat { ready in
                DispatchQueue.main.async {
                    guard self.task != nil else { return }
                    guard ready else { self.finish(false); return }
                    manager.dailyBackupIfNeeded { success in
                        DispatchQueue.main.async { self.finish(success) }
                    }
                }
            }
        }
    }
}
