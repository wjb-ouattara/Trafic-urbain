using System;
using System.Globalization;
using UnityEngine;

namespace Traffic
{
    /// <summary>Texts on the screen, in French like the web page: state, hint under the mouse, messages and keys.</summary>
    [RequireComponent(typeof(TrafficScene))]
    public class StatusPanel : MonoBehaviour
    {
        const float MessageDuration = 4;
        static readonly CultureInfo French = CultureInfo.GetCultureInfo("fr-FR");

        TrafficScene scene;
        GUIStyle clockStyle, textStyle, centredStyle;
        string message;
        float messageEnd;

        /// <summary>What a click would do, or null.</summary>
        public string Hint { get; set; }
        public string Message => Time.realtimeSinceStartup < messageEnd ? message : null;

        static float Scale => Mathf.Max(1, Screen.height / 900f);
        static Rect StateArea => new Rect(16 * Scale, 16 * Scale, 330 * Scale, 190 * Scale);
        static Rect KeysArea => new Rect(16 * Scale, Screen.height - 126 * Scale, 460 * Scale, 110 * Scale);

        void Awake() => scene = GetComponent<TrafficScene>();

        public void ShowMessage(string text)
        {
            message = text;
            messageEnd = Time.realtimeSinceStartup + MessageDuration;
        }

        /// <summary>True when the mouse is over a panel. The mouse counts from the bottom, panels from the top.</summary>
        public bool Covers(Vector2 mouse)
        {
            var point = new Vector2(mouse.x, Screen.height - mouse.y);
            return StateArea.Contains(point) || KeysArea.Contains(point);
        }

        public static string FormatClock(double seconds) =>
            TimeSpan.FromSeconds(Math.Floor(seconds) % 86400).ToString(@"hh\:mm\:ss");

        /// <summary>Street names come in French then Arabic, which this simple text display cannot join properly.</summary>
        public static string ShortName(string name)
        {
            if (string.IsNullOrWhiteSpace(name)) return "Rue sans nom";
            int arabic = 0;
            while (arabic < name.Length && (name[arabic] < '\u0600' || name[arabic] > '\u06FF')) arabic++;
            string start = name.Substring(0, arabic).TrimEnd(' ', '-', '/');
            return start.Length > 0 ? start : name;
        }

        public static string Describe(TrafficFrame frame, bool connected, string address)
        {
            if (!connected)
                return $"Pas de connexion à {address}, nouvelle tentative toutes les 2 s.\nLe serveur Python est-il lancé ?";
            if (frame == null) return "Connecté, en attente du trafic…";
            string state = frame.Finished ? "Scénario terminé" : frame.Paused ? "En pause"
                : "Vitesse réelle ×" + frame.ActualSpeed.ToString("0.#", French);
            return $"{frame.Scenario ?? "Simulation libre"}\n{state}\n{frame.Stats.Vehicles} véhicules, dont "
                   + $"{frame.Stats.Stopped} à l'arrêt\nVitesse moyenne {frame.Stats.MeanSpeedKmh.ToString("0.#", French)} km/h";
        }

        public static string DescribeVehicle(string type, float speedKmh)
        {
            switch (type)
            {
                case "accident": return "Véhicule accidenté";
                case "van": return $"Utilitaire, {speedKmh:0} km/h";
                case "truck": return $"Camion, {speedKmh:0} km/h";
                case "motorcycle": return $"Moto, {speedKmh:0} km/h";
                default: return $"Voiture, {speedKmh:0} km/h";
            }
        }

        static string DescribeKeys(CityCamera.View view)
        {
            const string actions = "\nClic : route = accident, capteur = panne, véhicule = suivre\nSuppr : dégager les accidents    V : une ou toutes les voies";
            switch (view)
            {
                case CityCamera.View.Free:
                    return "Caméra libre    Échap : vue d'ensemble\nZQSD : voler    A et E : descendre, monter    Maj : plus vite\nClic droit maintenu : regarder" + actions;
                case CityCamera.View.Follow:
                    return "Suivi d'un véhicule    Échap : vue d'ensemble\nMolette : distance    F : caméra libre    C : carrefour détaillé" + actions;
                default:
                    return "Vue d'ensemble    F : caméra libre    C : carrefour détaillé\nZQSD ou flèches : se déplacer    A et E : tourner    Molette : zoom" + actions;
            }
        }

        void OnGUI()
        {
            clockStyle ??= new GUIStyle(GUI.skin.label) { fontStyle = FontStyle.Bold };
            textStyle ??= new GUIStyle(GUI.skin.label) { wordWrap = true };
            centredStyle ??= new GUIStyle(GUI.skin.box) { alignment = TextAnchor.MiddleCenter };
            clockStyle.fontSize = Mathf.RoundToInt(30 * Scale);
            textStyle.fontSize = Mathf.RoundToInt(15 * Scale);
            centredStyle.fontSize = Mathf.RoundToInt(17 * Scale);
            centredStyle.normal.textColor = Color.white;

            string state = Describe(scene.Frame, scene.Connected, scene.serverAddress);
            string followed = scene.cityCamera.FollowedVehicle;
            if (followed != null && scene.Vehicles.TryGetState(followed, out string type, out float speed))
                state += "\nSuivi : " + DescribeVehicle(type, speed);
            GUILayout.BeginArea(StateArea, GUI.skin.box);
            GUILayout.Label(scene.Frame == null ? "--:--:--" : FormatClock(scene.Frame.Clock), clockStyle);
            GUILayout.Label(state, textStyle);
            GUILayout.EndArea();

            GUILayout.BeginArea(KeysArea, GUI.skin.box);
            GUILayout.Label(DescribeKeys(scene.cityCamera.Mode), textStyle);
            GUILayout.EndArea();

            DrawCentred(Message, Screen.height - 110 * Scale);
            DrawCentred(Hint, Screen.height - 60 * Scale);
            GUI.Label(new Rect(Screen.width - 370 * Scale, Screen.height - 30 * Scale, 370 * Scale, 26 * Scale),
                      "© contributeurs OpenStreetMap, simulation SUMO", textStyle);
        }

        void DrawCentred(string text, float top)
        {
            if (text == null) return;
            float width = centredStyle.CalcSize(new GUIContent(text)).x + 30 * Scale;
            GUI.Box(new Rect((Screen.width - width) / 2 + 60 * Scale, top, width, 40 * Scale), text, centredStyle);
        }
    }
}
