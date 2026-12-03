## New Beta Release Available: [Version 0.9.10.0](https://github.com/dotslashsoft/caspian-surveyor/releases/tag/v0.9.10.0)

[Documentation](docs/) |
[Keyboard Shortcuts](#keyboard-shortcuts) |
[Report a Bug](https://github.com/dotslashsoft/caspian-surveyor/issues)

# Caspian Surveyor

**An offline exploration companion for Elite Dangerous.**

> [!NOTE]
> On first launch, Caspian Surveyor reconstructs and persists
> historical exploration data from your available Elite Dangerous:
> Odyssey journal files. Depending on the size of your exploration
> history, this process may take several minutes.

## What is Caspian Surveyor?

Caspian Surveyor is an exploration companion for Elite Dangerous built to turn raw journal data into a persistent, readable record of your journey. It monitors the Elite Dangerous journal in real time, maintains exploration history across sessions, and presents current system data through an in-game HUD-style overlay.

The project aims to improve the exploration experience for the Elite Dangerous community by providing quality-of-life tools and contributing to a more satisfying exploration gameplay loop.

Caspian Surveyor operates entirely locally, without requiring
external services, accounts, or an internet connection for
its core functionality.

## Development Status

Development of Caspian Surveyor is active and ongoing.

**Current Version:** 0.9.10.0

## Installation

1. Download `CaspianSurveyor-0.9.10.0-Setup.exe` from the GitHub Releases page.

2. Because the installer is currently unsigned, Microsoft Edge or another browser may warn that the file is not commonly downloaded. Keep the file **only if you downloaded it from the official Caspian Surveyor GitHub release page**.

   In Microsoft Edge:
   - Open the download menu and choose **Keep**.
   - When prompted to confirm, choose **Keep anyway**.

3. Run the installer. Administrator privileges are not required.

4. Windows may display an **Unknown Publisher** or **Microsoft Defender SmartScreen** warning when the installer is launched.

   If Windows displays **Windows protected your PC**, select **More info** → **Run anyway** if you trust the file source.

## How to Use Caspian Surveyor
> [!IMPORTANT]
> Elite Dangerous must be running in Borderless Window mode for
> the Caspian Surveyor HUD to be visible over the game.
> Fullscreen mode is not supported by the HUD.

1. Launch Caspian Surveyor.
2. Launch Elite Dangerous.

   **Note:** A new Elite Dangerous journal is created approximately 10–15 seconds after reaching the main menu. Once the new journal is detected, Caspian Surveyor will begin populating the HUD data panels.

3. Caspian Surveyor was built to be minimally invasive. Program interaction, including exiting the application, is handled through keyboard shortcuts.

### Keyboard Shortcuts

- `Ctrl + Shift + M` - Toggle HUD visibility.
- `Ctrl + Shift + E` - Exit Caspian Surveyor.
- `Ctrl + Shift + R` - Toggle REBOUND panel.
- `Ctrl + Shift + U` - Open Caspian Surveyor's GitHub Releases
- `Ctrl + Alt + Right` - Navigate to the next planetary body.
- `Ctrl + Alt + Left` - Navigate to the previous planetary body.
- `Ctrl + Alt + Down` / `Ctrl + Alt + Up` - Toggle between planetary body orbital and physical data.
- `Ctrl + Alt + ]` - Toggle the planetary orbital and physical data legend.
- `Ctrl + Alt + Home` - Return to the default panel.

## What Caspian Surveyor Currently Does

- Live Elite Dangerous journal monitoring
- N-body gravitational simulations powered by REBOUND
- Long-term orbital evolution and system stability analysis
- Persistent simulation archives
- Current-system and body survey reconstruction
- Historical Odyssey journal ingestion and archive reconstruction
- Persistent exploration history
- SQLite-backed archive for systems, bodies, signals, and exobiology scans
- HUD-style exploration overlay
- Exobiology, biosignal, and planetary survey tracking
- Orbital and physical body data display
- Customizable HUD colors and theming
- Packaged Windows installer and portable build

## Known Limitations

- The installer is currently unsigned and may trigger an Unknown Publisher or Windows SmartScreen warning.
- Starting Caspian Surveyor after Elite Dangerous is already running is not currently supported. Launch Caspian Surveyor before launching Elite Dangerous.
- Caspian Surveyor currently supports Windows only.

## Reporting Bugs

Bug reports can be submitted through GitHub Issues. When reporting a bug, please include:

- Caspian Surveyor version
- A description of what happened
- Steps to reproduce the issue, if known
- The relevant Caspian Surveyor log file located within `%LOCALAPPDATA%\CaspianSurveyor\logs\`

## License

Caspian Surveyor is licensed under the GNU General Public License v3.0.

See [LICENSE](LICENSE) for the full license text.

Copyright (C) 2026 Brandon Bunch

## Roadmap

> **Note:** The roadmap is tentative and subject to change as
> development continues and feedback is received.

1. **Humanity Relocation Project (HRP)** - System suitability
   assessment, planetary habitability analysis, and relocation
   candidate scoring. Work in progress.

2. **Exobiology Quality of Life** - Genetic diversity sampling
   distance tracking and estimated biological survey payouts.
