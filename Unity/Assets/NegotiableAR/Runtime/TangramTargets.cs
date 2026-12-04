using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Networking;

namespace NegotiableAR
{
    [Serializable] public class TangramTarget { public string id, name; }
    [Serializable] class TangramTargetList { public TangramTarget[] targets; }

    public sealed class TangramTargets : MonoBehaviour
    {
        public AgentSettings settings;
        public PerceptionClient client;
        public AgentController agent;
        public AgentPanel panel;
        TangramTarget[] targets = Array.Empty<TangramTarget>();
        Texture2D image;
        Coroutine loadingImage;
        public string SelectedName
        {
            get { foreach (var target in targets) if (target.id == client.TargetId) return target.name; return "Choose a target"; }
        }
        public string Status { get; private set; } = "Loading targets…";
        void Start() { client.TargetChanged += OnTargetChanged; StartCoroutine(Load()); }
        IEnumerator Load()
        {
            using (var request = UnityWebRequest.Get(settings.serviceUrl.TrimEnd('/') + "/targets"))
            {
                Authorize(request); request.timeout = 5; yield return request.SendWebRequest();
                if (request.result != UnityWebRequest.Result.Success) { Status = "Targets unavailable"; yield break; }
                var result = JsonUtility.FromJson<TangramTargetList>(request.downloadHandler.text);
                targets = result?.targets ?? Array.Empty<TangramTarget>();
                Status = targets.Length + " targets · say 'make a cat'";
                panel.SetTargetImage(image, SelectedName); OnTargetChanged();
            }
        }
        void Authorize(UnityWebRequest request)
        {
            if (!string.IsNullOrEmpty(settings.accessToken)) request.SetRequestHeader("Authorization", "Bearer " + settings.accessToken);
        }
        public void Change(int direction)
        {
            if (targets.Length == 0) { StartCoroutine(Load()); return; }
            int index = Array.FindIndex(targets, target => target.id == client.TargetId);
            index = (index + direction + targets.Length) % targets.Length;
            client.SetTarget(targets[index].id);
            agent.Say("Let's build the " + targets[index].name + ". Show the pieces close to the camera, then ask for a hint.");
        }
        void OnTargetChanged()
        {
            panel.SetTargetImage(null, SelectedName);
            if (loadingImage != null) StopCoroutine(loadingImage);
            if (string.IsNullOrEmpty(client.TargetId)) return;
            loadingImage = StartCoroutine(LoadImage(client.TargetId));
        }
        IEnumerator LoadImage(string identifier)
        {
            using (var request = UnityWebRequestTexture.GetTexture(settings.serviceUrl.TrimEnd('/') + "/target-image?id=" + UnityWebRequest.EscapeURL(identifier)))
            {
                Authorize(request); request.timeout = 5; yield return request.SendWebRequest();
                if (request.result == UnityWebRequest.Result.Success && client.TargetId == identifier)
                {
                    if (image != null) Destroy(image);
                    image = DownloadHandlerTexture.GetContent(request); panel.SetTargetImage(image, SelectedName);
                }
            }
            loadingImage = null;
        }
        void OnDestroy() { if (client != null) client.TargetChanged -= OnTargetChanged; if (image != null) Destroy(image); }
    }
}
