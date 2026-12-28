cask "ChiliRocket" do
  version "VERSION"

  on_macos do
    arch arm: "arm64", intel: "amd64"

    sha256 arm:   "ARM_SHA256",
           intel: "AMD_SHA256"

    url "https://github.com/chen08209/ChiliRocket/releases/download/v#{version}/ChiliRocket-#{version}-macos-#{arch}.dmg"
  end

  name "ChiliRocket"
  desc "Multi-platform proxy client based on ClashMeta"
  homepage "https://github.com/chen08209/ChiliRocket"

  livecheck do
    url :url
    strategy :github_latest
  end

  depends_on :macos

  app "ChiliRocket.app"

  postflight_steps do
    run "/usr/bin/xattr",
        args:           ["-rd", "com.apple.quarantine", "{{appdir}}/ChiliRocket.app"],
        writable_paths: ["ChiliRocket.app"],
        writable_base:  :appdir
  end

  uninstall quit: "com.chilirocket.app"

  zap trash: [
    "~/Library/Application Support/com.chilirocket.app",
    "~/Library/Caches/com.chilirocket.app",
    "~/Library/Preferences/com.chilirocket.app.plist",
    "~/Library/Saved Application State/com.chilirocket.app.savedState",
  ]
end
