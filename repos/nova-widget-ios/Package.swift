// swift-tools-version: 5.9

import PackageDescription

let package = Package(
    name: "NOVAWidget",
    defaultLocalization: "en",
    platforms: [
        .iOS(.v15)
    ],
    products: [
        .library(name: "NOVAWidget", targets: ["NOVAWidget"])
    ],
    dependencies: [],
    targets: [
        .target(
            name: "NOVAWidget",
            dependencies: [],
            resources: [
                .process("Resources")
            ]
        ),
        .testTarget(
            name: "NOVAWidgetTests",
            dependencies: ["NOVAWidget"]
        )
    ]
)
