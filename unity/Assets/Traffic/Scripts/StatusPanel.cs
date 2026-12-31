using System;
using System.Collections.Generic;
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
        class ScreenButton
        {
            public string Row;
            public Func<string> Label;
            public Func<bool> IsSelected;
            public Action Press;
        }

        // drawn and clicked by hand: the buttons of OnGUI do not receive the mouse with the Input System
        readonly List<ScreenButton> buttons = new List<ScreenButton>();
        static readonly Color PanelColor = new Color(0.07f, 0.09f, 0.12f, 0.82f);       // readable by day and by night
        GUIStyle clockStyle, textStyle, centredStyle, buttonStyle;
        string message;
        float messageEnd;

        /// <summary>What a click would do, or null.</summary>
        public string Hint { get; set; }
        public string Message => Time.realtimeSinceStartup < messageEnd ? message : null;

        static float Scale => Mathf.Max(1, Screen.height / 900f);
        static Rect StateArea => new Rect(16 * Scale, 16 * Scale, 330 * Scale, 224 * Scale);
        static Rect KeysArea => new Rect(16 * Scale, Screen.height - 148 * Scale, 460 * Scale, 132 * Scale);

        static Rect ButtonsArea => new Rect(Screen.width - 566 * Scale, 16 * Scale, 550 * Scale, 190 * Scale);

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
            return StateArea.Contains(point) || KeysArea.Contains(point) || ButtonsArea.Contains(point);
        }

        /// <summary>Buttons with the same row title stand side by side, at the top right.</summary>
        public void AddButton(string row, Func<string> label, Func<bool> isSelected, Action press) =>
            buttons.Add(new ScreenButton { Row = row, Label = label, IsSelected = isSelected, Press = press });

        public void AddButton(string row, string label, Func<bool> isSelected, Action press) => AddButton(row, () => label, isSelected, press);

        /// <summary>Press the button under the mouse, if any.</summary>
        public void Press(Vector2 mouse)
        {
            var point = new Vector2(mouse.x, Screen.height - mouse.y);
            for (int i = 0; i < buttons.Count; i++)
                if (ButtonPlace(i, out _).Contains(point))
                {
                    buttons[i].Press();
                    return;
                }
        }

        Rect ButtonPlace(int index, out int row)
        {
            row = 0;
            int column = 0;
            for (int i = 1; i <= index; i++)
            {
                bool sameRow = buttons[i].Row == buttons[i - 1].Row;
                column = sameRow ? column + 1 : 0;
                if (!sameRow) row++;
            }
            return new Rect(ButtonsArea.x + (74 + column * 118) * Scale, ButtonsArea.y + (8 + row * 36) * Scale, 112 * Scale, 30 * Scale);
        }

        void DrawButtons()
        {
            Fill(ButtonsArea, PanelColor);
            for (int i = 0; i < buttons.Count; i++)
            {
                Rect place = ButtonPlace(i, out int row);
                if (i == 0 || buttons[i].Row != buttons[i - 1].Row)
                    GUI.Label(new Rect(ButtonsArea.x + 10 * Scale, place.y + 4 * Scale, 64 * Scale, place.height), buttons[i].Row, textStyle);
                bool selected = buttons[i].IsSelected();
                Fill(place, selected ? new Color(1, 0.76f, 0.28f) : new Color(0.2f, 0.25f, 0.3f));
                buttonStyle.normal.textColor = selected ? new Color(0.11f, 0.08f, 0.01f) : Color.white;
                GUI.Label(place, buttons[i].Label(), buttonStyle);
            }
        }

        static void Fill(Rect place, Color color)
        {
            Color usual = GUI.color;
            GUI.color = color;
            GUI.DrawTexture(place, Texture2D.whiteTexture);
            GUI.color = usual;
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

        /// <summary>Same figures and same sentence as the web page.</summary>
        public static string DescribeJunction(JunctionState junction)
        {
            JunctionSample now = junction?.Now;
            if (now == null) return "";
            string speed = now.SpeedKmh.HasValue ? now.SpeedKmh.Value.ToString("0", French) + " km/h" : "–";
            string wait = !now.WaitSeconds.HasValue ? "–" : now.WaitSeconds < 60 ? now.WaitSeconds + " s"
                : $"{now.WaitSeconds / 60} min {now.WaitSeconds % 60:00}";
            string text = $"\n\nCarrefour Zerktouni × Roudani\n{now.Stopped:0} voitures à l'arrêt, file {now.QueueLength} m\n{speed}, attente {wait} par voiture";
            if (junction.ReferenceState == "computing") return text + "\nCalcul de la version sans accident…";
            if (junction.Reference == null) return text;
            double difference = Math.Round(now.Stopped - junction.Reference.Stopped);
            return text + (Math.Abs(difference) < 3 ? "\nPresque comme sans accident"
                : $"\n{Math.Abs(difference)} à l'arrêt de {(difference > 0 ? "plus" : "moins")} que sans accident");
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
                    return "Suivi d'un véhicule    Échap ou glisser : quitter\nMolette : distance    F : caméra libre    C : carrefour" + actions;
                default:
                    return "Glisser (ou ZQSD) : se déplacer    Molette : zoom vers la souris\nGlisser avec le clic droit (ou A et E) : tourner\nC : carrefour    F : caméra libre    L : lumière" + actions;
            }
        }

        void OnGUI()
        {
            clockStyle ??= new GUIStyle(GUI.skin.label) { fontStyle = FontStyle.Bold };
            textStyle ??= new GUIStyle(GUI.skin.label) { wordWrap = true };
            centredStyle ??= new GUIStyle(GUI.skin.box) { alignment = TextAnchor.MiddleCenter };
            clockStyle.fontSize = Mathf.RoundToInt(30 * Scale);
            textStyle.fontSize = Mathf.RoundToInt(15 * Scale);
            buttonStyle ??= new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleCenter };
            buttonStyle.fontSize = Mathf.RoundToInt(13 * Scale);
            centredStyle.fontSize = Mathf.RoundToInt(17 * Scale);
            centredStyle.normal.textColor = Color.white;

            string state = Describe(scene.Frame, scene.Connected, scene.serverAddress);
            string followed = scene.cityCamera.FollowedVehicle;
            if (followed != null && scene.Vehicles.TryGetState(followed, out string type, out float speed))
                state += "\nSuivi : " + DescribeVehicle(type, speed);
            clockStyle.normal.textColor = textStyle.normal.textColor = Color.white;
            Fill(StateArea, PanelColor);
            if (scene.Connected) state += DescribeJunction(scene.Frame?.Junction);
            GUILayout.BeginArea(StateArea, GUI.skin.box);
            GUILayout.Label(scene.Frame == null ? "--:--:--" : FormatClock(scene.Frame.Clock), clockStyle);
            GUILayout.Label(state, textStyle);
            GUILayout.EndArea();

            Fill(KeysArea, PanelColor);
            GUILayout.BeginArea(KeysArea, GUI.skin.box);
            GUILayout.Label(DescribeKeys(scene.cityCamera.Mode), textStyle);
            GUILayout.EndArea();

            DrawButtons();
            DrawCentred(Message, Screen.height - 110 * Scale);
            DrawCentred(Hint, Screen.height - 60 * Scale);
            GUI.Label(new Rect(Screen.width - 370 * Scale, Screen.height - 30 * Scale, 370 * Scale, 26 * Scale),
                      "© contributeurs OpenStreetMap, simulation SUMO", textStyle);
        }

        void DrawCentred(string text, float top)
        {
            if (text == null) return;
            float width = centredStyle.CalcSize(new GUIContent(text)).x + 30 * Scale;
            var place = new Rect((Screen.width - width) / 2 + 60 * Scale, top, width, 40 * Scale);
            Fill(place, PanelColor);
            GUI.Box(place, text, centredStyle);
        }
    }
}
