using System;
using System.Collections;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace NegotiableAR
{
    public sealed class VoiceInput : MonoBehaviour
    {
        public AgentSettings settings;
        public AgentController agent;
        public PerceptionClient client;
        public MetaPerception perception;
        public bool IsRecording { get; private set; }
        public bool IsBusy { get; private set; }
        public string Status { get; private set; } = "Talk or hold right grip";
        public string Transcript { get; private set; } = "";
        AudioClip microphone;
        UnityWebRequest active;
        float started, lastSpeech;
        bool heardSpeech;
        string recordingTarget;
        readonly float[] meter = new float[512];
        [Serializable] class AudioRequest { public string audioBase64, language; }
        [Serializable] class Transcription { public string text, language; }
        [Serializable] class ChatRequest
        {
            public string sessionId, targetId, text, frameId, imageBase64;
            public TaskProfile task;
            public FocusSample foreground;
            public bool imageUnavailable;
        }
        [Serializable] class ChatReply { public string reply, signal, targetId; }

        public void Toggle()
        {
            if (IsRecording) StopAndSend();
            else if (!IsBusy && settings.microphoneEnabled) StartCoroutine(Begin());
        }

        void Update()
        {
            if (Input.GetKeyDown(KeyCode.T)) Toggle();
            if (OVRInput.GetDown(OVRInput.Button.PrimaryHandTrigger, OVRInput.Controller.RTouch) && !IsBusy) Toggle();
            if (OVRInput.GetUp(OVRInput.Button.PrimaryHandTrigger, OVRInput.Controller.RTouch) && IsRecording) StopAndSend();
            if (!IsRecording) return;
            int position = Microphone.GetPosition(null);
            if (position >= meter.Length)
            {
                microphone.GetData(meter, position - meter.Length);
                double energy = 0; foreach (float sample in meter) energy += sample * sample;
                if (Math.Sqrt(energy / meter.Length) > 0.012) { heardSpeech = true; lastSpeech = Time.unscaledTime; }
            }
            if (Time.unscaledTime - started >= settings.recordingSeconds ||
                (heardSpeech && Time.unscaledTime - started > 1 && Time.unscaledTime - lastSpeech > 0.9f)) StopAndSend();
        }

        IEnumerator Begin()
        {
            IsBusy = true; client.Suspended = true; client.InvalidatePending(); agent.StopVoiceForInput();
            recordingTarget = client.TargetId; Transcript = ""; Status = "Requesting microphone…";
#if UNITY_ANDROID && !UNITY_EDITOR
            if (!UnityEngine.Android.Permission.HasUserAuthorizedPermission(UnityEngine.Android.Permission.Microphone))
            {
                bool finished = false;
                var callbacks = new UnityEngine.Android.PermissionCallbacks();
                callbacks.PermissionGranted += _ => finished = true;
                callbacks.PermissionDenied += _ => finished = true;
                callbacks.PermissionDeniedAndDontAskAgain += _ => finished = true;
                UnityEngine.Android.Permission.RequestUserPermission(UnityEngine.Android.Permission.Microphone, callbacks);
                float deadline = Time.unscaledTime + 30;
                while (!finished && Time.unscaledTime < deadline) yield return null;
                if (!UnityEngine.Android.Permission.HasUserAuthorizedPermission(UnityEngine.Android.Permission.Microphone))
                {
                    Status = "Microphone permission needed"; Finish(); yield break;
                }
            }
#endif
            if (Microphone.devices.Length == 0) { Status = "No microphone available"; Finish(); yield break; }
            microphone = Microphone.Start(null, false, Mathf.Clamp(settings.recordingSeconds, 2, 10) + 1, 16000);
            if (microphone == null) { Status = "Could not start microphone"; Finish(); yield break; }
            started = lastSpeech = Time.unscaledTime; heardSpeech = false; IsRecording = true;
            Status = "Listening… speak, then pause or press Stop";
        }

        void StopAndSend()
        {
            if (!IsRecording || microphone == null) return;
            int position = Microphone.GetPosition(null);
            if (position <= 0) position = Mathf.Min(microphone.samples, Mathf.RoundToInt((Time.unscaledTime - started) * microphone.frequency));
            int sampleRate = microphone.frequency;
            position = Mathf.Min(position, sampleRate * Mathf.Clamp(settings.recordingSeconds, 2, 10));
            var samples = new float[Mathf.Max(1, position) * microphone.channels];
            int channels = microphone.channels; microphone.GetData(samples, 0);
            Microphone.End(null); Destroy(microphone); microphone = null; IsRecording = false;
            if (position < sampleRate / 4) { Status = "Recording too short; try Talk again"; Finish(); return; }
            byte[] wav = VoiceWav.Encode(samples, channels, sampleRate);
            StartCoroutine(Process(wav));
        }

        IEnumerator Process(byte[] wav)
        {
            Status = "Transcribing locally…";
            string response = null, error = null;
            yield return Post("/transcribe", new AudioRequest { audioBase64 = Convert.ToBase64String(wav), language = settings.speechLanguage }, (body, failure) => { response = body; error = failure; });
            if (error != null) { Status = "Speech unavailable; try Talk again"; Finish(); yield break; }
            Transcription transcription = null;
            try { transcription = JsonUtility.FromJson<Transcription>(response); } catch (Exception) { }
            if (string.IsNullOrWhiteSpace(transcription?.text)) { Status = "No clear speech; try again"; Finish(); yield break; }
            Transcript = transcription.text; Status = "Looking at the pieces…";
            var message = new ChatRequest { text = Transcript, sessionId = client.SessionId, targetId = client.TargetId, task = settings.task, imageUnavailable = true };
            bool captured = false;
            double deadline = Time.realtimeSinceStartupAsDouble + 1.5;
            while (!captured && Time.realtimeSinceStartupAsDouble < deadline)
            {
                bool pending = perception.Capture((bytes, frameId, captureTime, focus) =>
                {
                    if (bytes != null)
                    {
                        message.imageBase64 = Convert.ToBase64String(bytes); message.frameId = frameId;
                        message.foreground = focus; message.imageUnavailable = false;
                    }
                    captured = true;
                });
                if (pending) { while (!captured && Time.realtimeSinceStartupAsDouble < deadline) yield return null; break; }
                yield return null;
            }
            Status = "Thinking about your question…";
            response = error = null;
            yield return Post("/chat", message, (body, failure) => { response = body; error = failure; });
            if (error != null) { Status = "Agent unavailable; please retry"; Finish(); yield break; }
            ChatReply reply = null;
            try { reply = JsonUtility.FromJson<ChatReply>(response); } catch (Exception) { }
            if (reply == null) { Status = "Could not understand the response"; Finish(); yield break; }
            if (client.TargetId != recordingTarget) { Status = "Target changed; please ask again"; Finish(); yield break; }
            client.SetTarget(reply.targetId);
            if (!string.IsNullOrEmpty(reply.signal) && Enum.TryParse<UserSignal>(reply.signal, out var signal)) agent.Signal(signal);
            else if (!string.IsNullOrWhiteSpace(reply.reply)) agent.Say(reply.reply);
            agent.NoteConversation(); Status = "Talk or hold right grip"; Finish();
        }

        IEnumerator Post(string endpoint, object body, Action<string, string> complete)
        {
            for (int attempt = 0; attempt < 3; attempt++)
            {
                using (var request = new UnityWebRequest(settings.serviceUrl.TrimEnd('/') + endpoint, "POST"))
                {
                    active = request; request.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(body)));
                    request.downloadHandler = new DownloadHandlerBuffer(); request.timeout = 15;
                    request.SetRequestHeader("Content-Type", "application/json");
                    if (!string.IsNullOrEmpty(settings.accessToken)) request.SetRequestHeader("Authorization", "Bearer " + settings.accessToken);
                    yield return request.SendWebRequest(); active = null;
                    if (request.result == UnityWebRequest.Result.Success) { complete(request.downloadHandler.text, null); yield break; }
                    if (request.responseCode != 429 || attempt == 2) { complete(null, "HTTP " + request.responseCode); yield break; }
                }
                yield return new WaitForSecondsRealtime(0.5f * (attempt + 1));
            }
        }
        void Finish() { IsBusy = false; client.Suspended = false; client.InvalidatePending(); }
        void OnApplicationPause(bool paused) { if (paused && IsRecording) Cancel(); }
        void Cancel()
        {
            if (microphone != null) { Microphone.End(null); Destroy(microphone); microphone = null; }
            IsRecording = false;
            if (active != null) active.Abort();
            StopAllCoroutines(); active = null;
            if (client != null) Finish();
            Status = "Talk or hold right grip";
        }
        void OnDisable() { Cancel(); }
    }
}
