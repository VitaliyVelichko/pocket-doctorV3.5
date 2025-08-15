
import SwiftUI
public enum ClassicTheme {
    public static let bg = Color(red: 0.98, green: 0.99, blue: 1.0)
    public static let card = Color.white
    public static let accent = Color(red: 0.11, green: 0.45, blue: 0.97)
    public static let warn = Color(red: 1.00, green: 0.69, blue: 0.13)
    public static let danger = Color(red: 1.00, green: 0.35, blue: 0.37)
    public static let text = Color(red: 0.08, green: 0.16, blue: 0.25)
    public static let muted = Color(red: 0.47, green: 0.56, blue: 0.65)
    public static let radius: CGFloat = 14
}
struct Card<Content: View>: View {
    let title: String
    @ViewBuilder var content: () -> Content
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.headline).foregroundColor(ClassicTheme.text)
            content()
        }
        .padding(16)
        .background(ClassicTheme.card)
        .cornerRadius(ClassicTheme.radius)
        .shadow(color: .black.opacity(0.06), radius: 10, x: 0, y: 4)
    }
}
