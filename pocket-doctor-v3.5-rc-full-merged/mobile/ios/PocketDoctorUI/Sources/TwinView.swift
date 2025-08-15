
import SwiftUI

public struct TwinView: View {
    @StateObject private var api = ApiClient()
    @StateObject private var tokenStore = TokenStore()
    @State private var scenario = TwinScenario()
    @State private var result: TwinResponse?
    public init() {}
    public var body: some View {
        NavigationView {
            Form {
                Section(header: Text("Горизонт")) { Stepper("Тижнів: \(scenario.weeks)", value: $scenario.weeks, in: 4...12) }
                Section(header: Text("Зміни звичок")) {
                    Stepper("+ Ходьба: \(scenario.plus_walk_min_per_day) хв/день", value: $scenario.plus_walk_min_per_day, in: 0...120, step: 10)
                    Stepper("Δ Вага: \(Int(scenario.weight_change_percent)) %", value: $scenario.weight_change_percent, in: -15...15, step: 1)
                    Stepper("Медитація: \(scenario.meditation_days_per_week)x/тиж", value: $scenario.meditation_days_per_week, in: 0...7)
                    Stepper("🛌 Раніше спати: \(-min(0, scenario.sleep_schedule_shift_min)) хв", value: $scenario.sleep_schedule_shift_min, in: -120...0, step: 10)
                }
                Section { Button("Симулювати") { Task { await simulate() } }.disabled(!tokenStore.isAuthenticated) }
                if let r = result {
                    Section(header: Text("Прогноз (\(r.weeks) тиж.)")) {
                        MetricRow(name:"HRV", value:r.projections.point.hrv_ms, ci:r.projections.ci50.hrv_ms, unit:"мс")
                        MetricRow(name:"VO₂max", value:r.projections.point.vo2max, ci:r.projections.ci50.vo2max, unit:"мл/кг/хв")
                        MetricRow(name:"Сон", value:r.projections.point.sleep_hours, ci:r.projections.ci50.sleep_hours, unit:"год")
                        MetricRow(name:"Пульс спокою", value:r.projections.point.resting_hr, ci:r.projections.ci50.resting_hr, unit:"уд/хв")
                    }
                    Section(footer: Text(r.disclaimer)) { EmptyView() }
                }
            }
            .navigationTitle("Twin")
        }
    }
    private func simulate() async {
        guard tokenStore.isAuthenticated else { return }
        do { result = try await api.twinSimulate(token: tokenStore.token, scenario: scenario) }
        catch { print("Twin error:", error.localizedDescription) }
    }
}
struct MetricRow: View {
    let name: String; let value: Double; let ci: [Double]; let unit: String
    var body: some View {
        VStack(alignment: .leading) {
            HStack { Text(name).font(.headline); Spacer(); Text("\(value, specifier: "%.1f") \(unit)").foregroundColor(ClassicTheme.accent).bold() }
            if ci.count == 2 { Text("≈ \(ci[0], specifier: "%.1f") – \(ci[1], specifier: "%.1f") \(unit)").font(.footnote).foregroundColor(ClassicTheme.muted) }
        }
    }
}
