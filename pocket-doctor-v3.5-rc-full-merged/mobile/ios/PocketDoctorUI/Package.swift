
// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "PocketDoctorUI",
    platforms: [.iOS(.v16)],
    products: [.library(name: "PocketDoctorUI", targets: ["PocketDoctorUI"])],
    targets: [.target(name: "PocketDoctorUI", path: "Sources")]
)
