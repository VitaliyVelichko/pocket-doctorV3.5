
import SwiftUI

public struct TodayView: View {
    @StateObject private var api = ApiClient()
    @StateObject private var tokenStore = TokenStore()
    @State private var overview: DailyOverview?
    @State private var showLogin = false
    public init() {}
    public var body: some View {
        NavigationView {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let o = overview {
                        Card(title: "Readiness") { Text("\(o.readiness)%").font(.system(size: 34, weight: .bold)).foregroundColor(ClassicTheme.accent) }
                        HStack(spacing: 12) {
                            Card(title: "Сон") { Text("\(o.cards.sleep_hours ?? 0, specifier: "%.1f") год") }
                            Card(title: "Кроки") { Text("\(o.cards.steps ?? 0)") }
                        }
                        HStack(spacing: 12) {
                            Card(title: "HRV") { Text("\(o.cards.hrv_ms_avg ?? 0, specifier: "%.1f") мс") }
                            Card(title: "SpO₂") { Text("\(o.cards.spo2_avg ?? 0, specifier: "%.1f") %") }
                        }
                        Card(title: "Дії на сьогодні") {
                            if o.todayActions.isEmpty { Text("Все гаразд!").foregroundColor(ClassicTheme.muted) }
                            ForEach(o.todayActions.indices, id:\.self) { i in
                                let a = o.todayActions[i]
                                VStack(alignment: .leading) {
                                    Text(a.title).font(.subheadline).foregroundColor(ClassicTheme.text)
                                    if let tip = a.tip { Text(tip).foregroundColor(ClassicTheme.muted).font(.footnote) }
                                }.padding(.vertical, 6)
                            }
                        }
                    } else {
                        Text("Потягніть вниз для оновлення").foregroundColor(ClassicTheme.muted)
                    }
                }
                .padding(.horizontal, 16).padding(.top, 16)
            }
            .background(ClassicTheme.bg.ignoresSafeArea())
            .navigationTitle("Today")
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button(tokenStore.isAuthenticated ? "Вихід" : "Увійти") { if tokenStore.isAuthenticated { tokenStore.logout() } else { showLogin = true } }
                }
            }
        }
        .onAppear { if tokenStore.token.isEmpty { showLogin = true } else { Task { await load() } } }
        .refreshable { await load() }
        .sheet(isPresented: $showLogin) { LoginSheet(isPresented: $showLogin) }
    }
    private func load() async {
        guard tokenStore.isAuthenticated else { return }
        do { overview = try await api.dailyOverview(token: tokenStore.token) }
        catch { api.lastError = error.localizedDescription }
    }
}

struct LoginSheet: View {
    @Environment(\.dismiss) var dismiss
    @StateObject private var api = ApiClient()
    @AppStorage("authToken") var token: String = ""
    @State private var email = ApiConfig.email
    @State private var password = ApiConfig.password
    @Binding var isPresented: Bool
    var body: some View {
        NavigationView {
            Form {
                Section(header: Text("Обліковий запис")) {
                    TextField("Email", text: $email).keyboardType(.emailAddress).autocapitalization(.none)
                    SecureField("Пароль", text: $password)
                }
                Section { Button("Увійти") { Task { await doLogin() } } }
            }
            .navigationTitle("Авторизація")
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Закрити") { isPresented = false } } }
        }
    }
    private func doLogin() async {
        do { let t = try await api.login(email: email, password: password); token = t; isPresented = false }
        catch { print("Login error:", error.localizedDescription) }
    }
}
