using UnityEngine;

namespace NegotiableAR
{
    [CreateAssetMenu(menuName = "Negotiable AR/Settings")]
    public sealed class AgentSettings : ScriptableObject
    {
        [Tooltip("For USB testing use adb reverse tcp:8765 tcp:8765. For Wi-Fi use the PC's LAN IP.")]
        public string serviceUrl = "http://127.0.0.1:8765";
        public string accessToken = "";
        public TaskProfile task = new TaskProfile { kind = "tangram", name = "Seven-piece tangram", goal = "Choose a target and build it with all seven tangram pieces.", distinctiveItems = new[] { "two large triangles", "one medium triangle", "two small triangles", "one square", "one parallelogram" }, constraints = "Use all seven pieces without overlap. Guide one step at a time toward the selected reference; do not assume piece colors match the card." };
        public AgentConfig policy = new AgentConfig();
        public float sampleInterval = 1.5f;
        public float requestTimeoutSeconds = 9;
        public int imageWidth = 512;
        [Range(25, 90)] public int jpegQuality = 65;
        [Header("Task foreground")]
        public bool focusForeground = true;
        [Tooltip("Normalized RGB image region, with origin at the bottom-left. Excludes upper room background.")]
        public Rect taskImageRegion = new Rect(0.12f, 0.04f, 0.76f, 0.72f);
        public bool useDepthBackgroundMask = true;
        public bool requireDepthForTask = true;
        [Range(0.15f, 0.49f)] public float foregroundDistanceMetres = 0.45f;
        [Range(0.005f, 0.025f)] public float depthEdgeToleranceMetres = 0.015f;
        [Header("Voice conversation")]
        public bool microphoneEnabled = true;
        public string speechLanguage = "en";
        [Range(2, 10)] public int recordingSeconds = 8;
        public bool showJointMarkers = true;
        public bool speak = true;
        public bool logObservations = false;
    }
}
