# Negotiable AR Agent — Quest 3

A Unity **6000.3.27f1** Quest 3 prototype for reference-guided tangram construction, with a near-camera depth filter, colored-piece/tabletop segmentation, hand tracking, local visual-language perception, microphone conversation, speech/subtitles, and negotiable assistance timing.

Open the **`Unity/` directory** as the Unity project, then open `Assets/NegotiableAR/Scenes/QuestAgent.unity`. The project uses the Built-in Render Pipeline with Meta's matching depth shader. No URP assets are required.

## Run on this machine

Portable Ollama, Qwen3-VL 2B, and local Whisper base speech recognition have been installed under ignored `.tools/`. Python 3.12+ is required. The service uses a workspace virtual environment with OpenCV, NumPy, Pillow, and faster-whisper; `Start-Local.ps1` selects it automatically.

```powershell
.\scripts\Start-Local.ps1
```

For a new machine, install Python 3.12+, run `scripts/Install-Local.ps1` and `scripts/Install-VoiceVision.ps1`, then `scripts/Start-Local.ps1`. The runtime/models require several GB of disk space. The VLM uses the GPU; Whisper runs locally on CPU with INT8 quantization.

With Quest in developer mode and USB debugging authorized:

```powershell
adb reverse tcp:8765 tcp:8765
adb install -r Unity\Builds\NegotiableAR.apk
adb shell am start -n org.research.negotiablear/com.unity3d.player.UnityPlayerGameActivity
```

This workspace also has ADB at `.tools/android-sdk/platform-tools/adb.exe`. The default Unity service URL is `http://127.0.0.1:8765`; `adb reverse` maps that address from Quest to the PC. Grant headset-camera and spatial-data access in the headset. Keep the PC service running. RGB access should be tested with a standalone APK; ordinary editor Play mode does not provide a Quest camera feed.

For Wi-Fi, run `scripts/Start-Local.ps1 -Lan -Token '<chosen token>'`; set `AgentSettings.serviceUrl` to the PC's LAN address and `accessToken` to the same token. Add that exact PC address as a `<domain>` in `Assets/NegotiableAR/Network/local_bridge_security.xml` and rebuild, or use HTTPS. The shipped network configuration permits HTTP only to localhost for USB forwarding. Allow the service on the Windows **private** network if prompted. Do not commit tokens in settings assets.

## Configure and build

Select `Assets/NegotiableAR/Resources/AgentSettings.asset` to edit the task profile, timing, image size, speech language, microphone, and service endpoint. The default task is a seven-piece tangram with a user-selected reference. Completion is checked with the participant rather than certified by an exact geometric solver.

The generated scene and Android OpenXR settings are included. **Negotiable AR → Create or rebuild Quest scene** regenerates the scene and wiring while preserving the settings asset. It replaces the generated scene; save custom scene changes separately. **Window → Meta → Tools → Project Setup Tool** shows Meta's platform checks.

```powershell
.\scripts\Build-Quest.ps1
```

The development APK is written to `Unity/Builds/NegotiableAR.apk`. Unity Hub must include Android Build Support, OpenJDK, Android SDK/NDK, and CMake. On this machine, the incomplete Android installation was supplemented under `.tools/android-sdk` (SDK 36, build tools 36.0.0, NDK r27c, CMake 3.22.1); the build script detects it. The Unity Android external-tool paths may point there after building when their previous paths were invalid.

Packages are pinned and locked: Meta XR Core/MRUK 85.0.0, Unity OpenXR 1.15.1, Unity OpenXR: Meta 2.3.0, and XR Management 4.5.4. The actual installed SDK sources were used to verify component names and settings.

## Headset controls

Point at a panel button and pinch, or point a controller and press its index trigger. To move the panel, aim at its **GRAB TO MOVE title bar**, hold the pinch or trigger, move it, and release. While dragging with a controller, the thumbstick adjusts its distance. Losing tracking releases the panel; a held gesture cannot activate another button when tracking returns. The panel stays where you place it.

The panel supports **Help**, **Yes, hint**, **Not now**, **Quiet**, **More often**, **Less often**, **Resume**, **Talk/Stop**, and target **Previous/Next** controls. Yes/Not now appear only while an offer is pending. The chosen target is shown without stretching its proportions.

Controller shortcuts: **A** Help, **X** accept, **B** decline, **Y** Quiet. Hold the **right grip** to speak; release it to submit. The Talk button also starts recording and changes to Stop. Recording ends after a speech pause or eight seconds. Editor keyboard equivalents are H/Y/N/Q, with **T** for Talk. Accept the headset microphone permission on first use. Start facing the task; dragging the panel does not move the workspace reference. The mint cube is a depth-occlusion probe.

## Foreground task focus

Before encoding, the GPU crops to the lower central task area (76% of RGB width, 72% of height) and masks surfaces beyond **0.45 m** from the RGB camera. The range is clamped below 0.5 m. Its 1.5 cm transition lies inside the cutoff. RGB rays are reprojected into left-eye environment depth using the timestamped camera pose and Meta depth matrices.

The panel reports **Task depth <0.45m**. Unknown depth and pixels outside depth coverage are masked. By default, camera inference waits for valid depth rather than sending an unrestricted view. Masking affects only the VLM input. Keep the physical pieces within 45 cm, inside the lower central camera region.

Depth cannot separate thin pieces from their support table at the same distance. The PC therefore removes low-saturation background and broad dominant tabletop colors, retains candidate colored pieces, and sends that cleaned image to the VLM. It also supplies approximate color/polygon evidence. This is tuned for a contrasting **colored tangram set**: neutral pieces or colors indistinguishable from the table need a different segmentation setup. Counted color regions are candidates, not a reliable physical-piece count.

## Tangram targets and voice guidance

The reference library contains **29 targets**: 25 complete visible cards extracted from the supplied MEGI poster, plus verified seven-piece square, rectangle, right triangle and parallelogram layouts. Sources and target metadata are in `server/tangram_catalog.json`; preparation can be reproduced with `scripts/prepare_tangram_references.py`. The set includes cat, sleepy cat, camel, rabbit, chicken, duck, fish, swan, shark, turtle, butterfly, horse, cow, bear, shoe, plane, shirt, rocket, key, sailboat, candle, house, triangle, and variants. It does not claim to contain all 96 advertised cards.

Choose a target using Previous/Next, or press Talk and say **“Let's make a cat.”** The agent uses the selected card as a visual reference. Most targets have seven placement instructions derived from the reference's piece regions and edge directions; ambiguous card contours use image-backed VLM coaching. Match shape and size: colors in your kit can differ from the reference.

Say **“done”** or **“next step”** to advance a numbered placement, **“repeat”** to hear it again, or **“previous step”** to go back. Progress advances from explicit user responses. Arbitrary questions such as **“Why would I flip the parallelogram?”** use the current cleaned camera frame, target reference, and recent conversation. The agent asks the participant to check all seven pieces and the finished outline; it does not certify exact geometry from a single photo.

Voice also supports **“yes please,” “not now,” “quiet,” “resume,” “more help,”** and **“less help.”** Quiet mode still permits direct questions. Speech recognition defaults to English (`speechLanguage = en`); the installed model is multilingual and the setting can be changed. Audio is processed locally, discarded after the request, and is not saved. User transcripts are shown in the panel; short dialogue/frame caches remain in PC memory for up to ten minutes. The microphone is active only during a Talk/grip recording, and agent speech is stopped before recording.

Active movement suppresses automatic offers. A pause can elicit an offer; silence does not accept it. Declined and ignored offers lengthen the interval. Help remains available even in quiet mode. Subtitles work if voice is unavailable.

## Verification

```powershell
dotnet run --project tests/PolicyChecks
.tools\service-env\Scripts\python.exe -m unittest discover -s server -v
.tools\service-env\Scripts\python.exe scripts/smoke_tangram_voice.py
```

The first command needs .NET 10. The voice smoke test needs a running Ollama instance and uses synthesized test speech plus a synthetic image. Policy, audio, HTTP, tabletop-filter, target-selection, and dialogue tests cover the main failure paths. `Negotiable AR → Run drag and image checks` verifies GPU masking and interaction behavior in Unity. See `docs/validation.md` for actual results and remaining hardware checks.

## Boundaries

The VLM returns sampled piece labels and scene descriptions; exact physical-piece tracking and automatic geometric solution validation remain future work. Hand bones come from Meta tracking independently of VLM latency. Model boxes are relative to the processed crop. The negotiation policy controls unsolicited timing, while reference placements and the VLM supply guidance. The reference library adds task knowledge through context; model weights are unchanged.

See [architecture](docs/architecture.md) and [Quest validation](docs/validation.md).

## Official references

- [Meta Passthrough Camera API](https://developers.meta.com/vr/documentation/unity/unity-pca-documentation/) and [official samples](https://github.com/oculus-samples/Unity-PassthroughCameraApiSamples).
- [Meta Depth API samples](https://github.com/oculus-samples/Unity-DepthAPI).
- [Qwen3-VL 2B Instruct](https://ollama.com/library/qwen3-vl:2b-instruct) and [Ollama chat API](https://docs.ollama.com/api/chat).
- [Unity Android dependency versions](https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/android/getting-started/sdksetup/supported-dependency-versions).
- [NRICH Tangrams](https://nrich.maths.org/problems/tangrams?tab=help) and [Tangram Browser](https://nrich.maths.org/interactive-environments/tangram-browser), University of Cambridge: seven-piece construction rules, square reconstruction, and reference-based puzzle solving.
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and [the installed local Whisper base weights](https://huggingface.co/Systran/faster-whisper-base).

Meta SDK packages and local model/runtime downloads retain their upstream licenses. They are not vendored into the repository.
