using System;
using UnityEngine;
using UnityEngine.InputSystem;

namespace Traffic
{
    /// <summary>
    /// Mouse and keyboard actions on the city. Nothing is changed here: commands go to the server, and the
    /// display only follows what the server sends back.
    /// </summary>
    [RequireComponent(typeof(TrafficScene), typeof(StatusPanel))]
    public class TrafficControls : MonoBehaviour
    {
        const float ClickMargin = 5;                    // pixels
        const int DemoSpeed = 10;
        const float IdleDelay = 2;                      // seconds before an unused mouse stops highlighting things

        public enum Target { Nothing, Vehicle, Sensor, Road }

        TrafficScene scene;
        StatusPanel panel;
        MeshRenderer pointer, roadHighlight;
        Vector2 pressedAt, lastPosition;
        bool pressedOnCity;
        float lastMouseUse;
        Func<bool> awaited;             // becomes true when the server has applied the last request
        string awaitedMessage;
        Road highlightedRoad;

        // what is under the mouse
        public Target Hovered { get; private set; }
        string hoveredId;
        Vector3 hoveredPoint;

        public bool AllLanes { get; private set; } = true;

        void Awake()
        {
            scene = GetComponent<TrafficScene>();
            panel = GetComponent<StatusPanel>();
            pointer = CreateMarker("Pointer", scene.cube);
            roadHighlight = CreateMarker("Highlighted road", null);
            panel.AddButton("Temps", () => scene.Frame == null || scene.Frame.Time > 0 ? "Continuer" : "Démarrer", () => IsPaused(false), () => SetPaused(false));
            panel.AddButton("Temps", "Pause", () => IsPaused(true), () => SetPaused(true));
            panel.AddButton("Fenêtre", "Réduire", () => false, ProgramWindow.Minimise);
            AddLightButton("Jour", DayNight.Lighting.Day);
            AddLightButton("Fin d'après-midi", DayNight.Lighting.Evening);
            AddLightButton("Nuit", DayNight.Lighting.Night);
            AddLightButton("Heure simulée", DayNight.Lighting.Clock);
            panel.AddButton("Vue", "Carrefour", () => false, scene.ShowJunction);
            panel.AddButton("Vue", "Twin Center", () => false, scene.ShowTwinCenter);
            panel.AddButton("Vue", "Toute la ville", () => false, scene.ShowWholeCity);
            AddDemoButton("Trafic normal", "demo_normal");
            AddDemoButton("Heure de pointe", "demo_rush_hour");
            AddDemoButton("Accident", "demo_accident");
        }

        /// <summary>Starts a short scenario from zero, fast enough to be shown in five minutes. Same as in the web page.</summary>
        void AddDemoButton(string label, string scenario) =>
            panel.AddButton("Démo", label, () => scene.Frame?.ScenarioId == scenario, () =>
            {
                Send(Commands.Restart(scenario));       // the server answers with its own message
                scene.Send(Commands.SetSpeed(DemoSpeed));
            });

        bool IsPaused(bool paused) => scene.Frame != null && !scene.Frame.Finished && scene.Frame.Paused == paused;

        void SetPaused(bool paused)
        {
            if (scene.Connected && scene.Frame != null && scene.Frame.Finished) panel.ShowMessage("Scénario terminé : choisir une démo pour recommencer");
            else Send(Commands.SetPaused(paused), () => scene.Frame.Paused == paused, paused ? "Simulation en pause" : "La simulation avance");
        }

        void AddLightButton(string label, DayNight.Lighting choice) =>
            panel.AddButton("Lumière", label, () => scene.dayNight.Choice == choice, () => scene.SetLight(choice));

        MeshRenderer CreateMarker(string markerName, Mesh mesh)
        {
            var marker = new GameObject(markerName, typeof(MeshFilter), typeof(MeshRenderer));
            marker.GetComponent<MeshFilter>().sharedMesh = mesh;
            var markerRenderer = marker.GetComponent<MeshRenderer>();
            markerRenderer.sharedMaterial = scene.materials.Highlight;
            markerRenderer.enabled = false;
            return markerRenderer;
        }

        void Update()
        {
            if (Keyboard.current != null) ReadKeys(Keyboard.current);
            AnnounceConfirmation();
            Mouse mouse = Mouse.current;
            if (mouse == null || !scene.HasCity) return;
            Vector2 position = mouse.position.ReadValue();
            bool onScreen = position.x >= 0 && position.y >= 0 && position.x < Screen.width && position.y < Screen.height;
            bool onPanel = panel.Covers(position), dragging = scene.cityCamera.IsDragging;
            // a drag started on the city goes on over a panel
            scene.cityCamera.MouseOnPanel = (onPanel || !onScreen) && !dragging;
            FindTarget(position, onScreen && !onPanel && !dragging && !mouse.rightButton.isPressed);
            if (position != lastPosition || mouse.leftButton.isPressed) lastMouseUse = Time.realtimeSinceStartup;
            lastPosition = position;
            ShowTarget(Time.realtimeSinceStartup - lastMouseUse < IdleDelay);
            if (mouse.leftButton.wasPressedThisFrame)
            {
                pressedAt = position;
                pressedOnCity = onScreen && !onPanel;
                if (onScreen) panel.Press(position);
            }
            if (mouse.leftButton.wasReleasedThisFrame && pressedOnCity && !dragging && (position - pressedAt).magnitude <= CityCamera.DragStart) Click();
        }

        void ReadKeys(Keyboard keyboard)
        {
            if (keyboard.deleteKey.wasPressedThisFrame) Send(Commands.ClearAccidents(), () => scene.Frame.Accidents.Length == 0, "Plus aucun accident");
            if (keyboard.fKey.wasPressedThisFrame) scene.cityCamera.ToggleFree();
            if (keyboard.escapeKey.wasPressedThisFrame) scene.cityCamera.ShowOverview();
            if (keyboard.cKey.wasPressedThisFrame) scene.ShowJunction();
            if (keyboard.lKey.wasPressedThisFrame) scene.SetLight((DayNight.Lighting)(((int)scene.dayNight.Choice + 1) % 4));
            if (keyboard.vKey.wasPressedThisFrame)
            {
                AllLanes = !AllLanes;
                panel.ShowMessage(AllLanes ? "Un accident bloquera toutes les voies du sens" : "Un accident bloquera une seule voie");
            }
        }

        /// <summary>Vehicles first, then sensors, then roads: the smallest things are on top of the others.</summary>
        void FindTarget(Vector2 position, bool available)
        {
            Hovered = Target.Nothing;
            if (!available) return;
            var lens = scene.cityCamera.GetComponent<Camera>();
            Ray ray = lens.ScreenPointToRay(position);
            float metresPerPixel = 2 * Mathf.Tan(lens.fieldOfView * Mathf.Deg2Rad / 2) / Screen.height;
            // distance to the ground point; when looking at the sky, only nearby vehicles can be meant
            float reach = ray.direction.y < -0.01f ? ray.origin.y / -ray.direction.y : 100;
            float margin = metresPerPixel * reach * ClickMargin;

            hoveredId = scene.Vehicles.Pick(ray, margin);
            if (hoveredId != null)
            {
                Hovered = Target.Vehicle;
                scene.Vehicles.TryGetPose(hoveredId, out hoveredPoint, out _);
                return;
            }
            hoveredId = scene.Sensors.Pick(ray, margin);
            if (hoveredId != null)
            {
                Hovered = Target.Sensor;
                hoveredPoint = scene.Sensors.PositionOf(hoveredId);
                return;
            }
            if (ray.direction.y >= -0.01f) return;
            Vector3 ground = ray.GetPoint(reach);
            Road road = scene.Roads.Find(new Vector2(ground.x, ground.z), Mathf.Min(margin, 20), out Vector2 axisPoint);
            if (road == null) return;
            Hovered = Target.Road;
            hoveredId = road.Id;
            hoveredPoint = new Vector3(axisPoint.x, 0, axisPoint.y);
            if (road != highlightedRoad)
            {
                highlightedRoad = road;
                var filter = roadHighlight.GetComponent<MeshFilter>();
                if (filter.sharedMesh != null) Destroy(filter.sharedMesh);
                filter.sharedMesh = CityMeshes.SingleRoad(road, scene.Geo);
            }
        }

        void ShowTarget(bool mouseInUse)
        {
            pointer.enabled = mouseInUse && Hovered != Target.Nothing;
            roadHighlight.enabled = mouseInUse && Hovered == Target.Road;
            if (!pointer.enabled)
            {
                panel.Hint = null;
                return;
            }
            float scale = scene.DisplayScale;
            pointer.transform.position = hoveredPoint + Vector3.up * (7 * scale);
            pointer.transform.localScale = new Vector3(0.8f, 4, 0.8f) * scale;
            switch (Hovered)
            {
                case Target.Vehicle:
                    panel.Hint = "Véhicule : cliquer pour le suivre";
                    break;
                case Target.Sensor:
                    panel.Hint = scene.Sensors.HasFailed(hoveredId)
                        ? "Capteur en panne : cliquer pour le réparer" : "Capteur : cliquer pour le mettre en panne";
                    break;
                case Target.Road:
                    panel.Hint = $"{StatusPanel.ShortName(highlightedRoad.Name)} : cliquer pour créer un accident";
                    break;
            }
        }

        void Click()
        {
            switch (Hovered)
            {
                case Target.Vehicle:
                    scene.cityCamera.Follow(hoveredId);
                    break;
                case Target.Sensor:
                    string road = hoveredId;
                    bool failed = !scene.Sensors.HasFailed(road);
                    Send(Commands.SetSensorFailure(road, failed), () => scene.Sensors.HasFailed(road) == failed,
                         failed ? "Capteur en panne" : "Capteur réparé");
                    break;
                case Target.Road:
                    scene.Geo.ToLonLat(hoveredPoint, out double lon, out double lat);
                    Send(Commands.CreateAccident(lon, lat, AllLanes));      // the server answers with its own message
                    break;
            }
        }

        void Send(object command, Func<bool> applied = null, string confirmation = null)
        {
            bool sent = scene.Send(command);
            panel.ShowMessage(sent ? "Demande envoyée…" : "Pas de connexion : demande non envoyée");
            awaited = sent ? applied : null;
            awaitedMessage = confirmation;
        }

        void AnnounceConfirmation()
        {
            if (awaited == null || scene.Frame == null || !awaited()) return;
            panel.ShowMessage(awaitedMessage);
            awaited = null;
        }
    }
}
