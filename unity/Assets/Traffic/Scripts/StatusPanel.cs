using System;
using System.Globalization;
using UnityEngine;

namespace Traffic
{
    /// <summary>Clock, scenario and connection state in a corner of the screen (in French, like the web page).</summary>
    [RequireComponent(typeof(TrafficScene))]
    public class StatusPanel : MonoBehaviour
    {
        TrafficScene scene;
        static readonly CultureInfo French = CultureInfo.GetCultureInfo("fr-FR");
        GUIStyle clockStyle, textStyle;

        void Awake() => scene = GetComponent<TrafficScene>();

        public static string FormatClock(double seconds) =>
            TimeSpan.FromSeconds(Math.Floor(seconds) % 86400).ToString(@"hh\:mm\:ss");

        public static string Describe(TrafficFrame frame, bool connected, string address)
        {
            if (!connected)
                return $"Pas de connexion à {address}, nouvelle tentative toutes les 2 s.\nLe serveur Python est-il lancé ?";
            if (frame == null) return "Connecté, en attente du trafic…";
            string state = frame.Finished ? "Scénario terminé" : frame.Paused ? "En pause" : "Vitesse réelle ×" + frame.ActualSpeed.ToString("0.#", French);
            return $"{frame.Scenario ?? "Simulation libre"}\n{state}\n{frame.Stats.Vehicles} véhicules, dont "
                   + $"{frame.Stats.Stopped} à l'arrêt\nVitesse moyenne {frame.Stats.MeanSpeedKmh.ToString("0.#", French)} km/h";
        }

        void OnGUI()
        {
            float scale = Mathf.Max(1, Screen.height / 900f);
            clockStyle ??= new GUIStyle(GUI.skin.label) { fontStyle = FontStyle.Bold };
            textStyle ??= new GUIStyle(GUI.skin.label) { wordWrap = true };
            clockStyle.fontSize = Mathf.RoundToInt(30 * scale);
            textStyle.fontSize = Mathf.RoundToInt(15 * scale);
            GUILayout.BeginArea(new Rect(16 * scale, 16 * scale, 330 * scale, 170 * scale), GUI.skin.box);
            GUILayout.Label(scene.Frame == null ? "--:--:--" : FormatClock(scene.Frame.Clock), clockStyle);
            GUILayout.Label(Describe(scene.Frame, scene.Connected, scene.serverAddress), textStyle);
            GUILayout.EndArea();
            GUILayout.BeginArea(new Rect(16 * scale, Screen.height - 46 * scale, 350 * scale, 32 * scale), GUI.skin.box);
            GUILayout.Label("© contributeurs OpenStreetMap, simulation SUMO", textStyle);
            GUILayout.EndArea();
        }
    }
}
