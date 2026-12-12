// toohuman - ReXGlue Recompiled Project
//
// Customize your app by overriding virtual hooks from rex::ReXApp.

#pragma once

#include <rex/rex_app.h>
#include "guest_hooks.h"

class ToohumanApp : public rex::ReXApp {
 public:
  using rex::ReXApp::ReXApp;

  static std::unique_ptr<rex::ui::WindowedApp> Create(
      rex::ui::WindowedAppContext& ctx) {
    return std::unique_ptr<ToohumanApp>(new ToohumanApp(ctx, "toohuman",
        PPCImageConfig));
  }

  // Place the cvar config (including keybinds, resolution scale and the FPS
  // cap edited through the F4 settings overlay) next to the saves in user data
  // rather than in the build directory, so the same install can run several
  // profiles with different settings and a rebuilt or moved build keeps them.
  void OnConfigurePaths(rex::PathConfig& paths) override {
    if (!paths.user_data_root.empty()) {
      paths.config_path = paths.user_data_root / "toohuman.toml";
    }
  }

  void OnPostSetup() override { toohuman::InstallEquipProbe(*runtime()); }

  // Override virtual hooks for customization:
  // void OnPostInitLogging() override {}
  // void OnPreSetup(rex::RuntimeConfig& config) override {}
  // void OnLoadXexImage(std::string& xex_image) override {}
  // void OnPostLoadXexImage() override {}
  // void OnCreateDialogs(rex::ui::ImGuiDrawer* drawer) override {}
  // std::unique_ptr<rex::ui::ImGuiDialog> CreateAchievementsOverlay() override;
  // std::unique_ptr<rex::ui::AchievementNotificationDialog>
  // CreateAchievementNotificationDialog() override;
  // void OnShutdown() override {}
  // void OnConfigurePaths(rex::PathConfig& paths) override {}
};
