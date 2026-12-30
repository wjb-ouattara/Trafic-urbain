using UnityEngine;
using UnityEngine.Rendering;

namespace Traffic
{
    /// <summary>Sun, sky, haze, ambient light and reflections for the time of day sent by the server.</summary>
    public class DayNight : MonoBehaviour
    {
        const float Sunrise = 6.5f, Sunset = 19;    // hours, about the yearly average in Casablanca
        const float HighestSun = 62;                // degrees
        const float SunInPhoto = 0.595f;            // place of the sun in the sky photo, from 0 (left) to 1 (right)
        const float ReflectionStep = 1.5f;          // the reflections are renewed when the sun has moved by this many degrees

        /// <summary>Objects in this layer (vehicles, sensors, lights) are not reflected: they would leave frozen images.</summary>
        public const int MovingLayer = 1;

        public Light sun;
        Material sky;
        ReflectionProbe skyReflections, streetReflections;
        float reflectedHeight = float.NaN;
        int skyRender = -1, streetRender = -1;      // -1 when nothing was asked yet

        /// <summary>Light chosen on the screen. It only changes the picture: the time of the simulation stays the same.</summary>
        public enum Lighting { Day, Evening, Night, Clock }

        public Lighting Choice { get; set; } = Lighting.Day;
        public bool IsNight { get; private set; }

        void Awake()
        {
            // a copy: changing the original would modify the project file
            if (RenderSettings.skybox != null) RenderSettings.skybox = sky = new Material(RenderSettings.skybox);
            skyReflections = AddReflections("Sky reflections", 20000, 0, 0);
        }

        void OnDestroy() => Destroy(sky);

        /// <summary>Around this point, vehicles and windows also reflect the street, not only the sky.</summary>
        public void SetStreet(Vector3 centre, float size)
        {
            if (streetReflections == null) streetReflections = AddReflections("Street reflections", size, ~(1 << MovingLayer), 1);
            streetReflections.transform.position = centre + Vector3.up * 4;
            reflectedHeight = float.NaN;
        }

        ReflectionProbe AddReflections(string objectName, float size, int visibleLayers, int importance)
        {
            var probe = new GameObject(objectName, typeof(ReflectionProbe)).GetComponent<ReflectionProbe>();
            probe.transform.SetParent(transform, false);
            probe.mode = ReflectionProbeMode.Realtime;
            probe.refreshMode = ReflectionProbeRefreshMode.ViaScripting;
            probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.IndividualFaces;
            probe.clearFlags = ReflectionProbeClearFlags.Skybox;
            probe.resolution = 128;
            probe.hdr = true;
            probe.size = new Vector3(size, size, size);
            probe.blendDistance = importance * 30;
            probe.importance = importance;
            probe.cullingMask = visibleLayers;
            probe.farClipPlane = 1500;
            probe.shadowDistance = 0;
            return probe;
        }

        /// <summary>Height of the sun above the horizon in degrees, negative at night.</summary>
        public static float SunHeight(double clock)
        {
            float hour = (float)(clock / 3600 % 24), day = Sunset - Sunrise;
            if (hour >= Sunrise && hour <= Sunset) return HighestSun * Mathf.Sin(Mathf.PI * (hour - Sunrise) / day);
            return -HighestSun * Mathf.Sin(Mathf.PI * Mathf.Repeat(hour - Sunset, 24) / (24 - day));
        }

        /// <summary>Time of day used for the light, in seconds.</summary>
        public static double LightClock(Lighting choice, double clock)
        {
            switch (choice)
            {
                case Lighting.Day: return 10.5 * 3600;
                case Lighting.Evening: return 18.1 * 3600;
                case Lighting.Night: return 22 * 3600;
                default: return clock;
            }
        }

        public void Show(double clock)
        {
            clock = LightClock(Choice, clock);
            float height = SunHeight(clock), hour = (float)(clock / 3600 % 24);
            float dusk = Mathf.SmoothStep(0, 1, Mathf.InverseLerp(-9, 3, height));  // 0 at night, 1 when the sun is on the horizon
            float day = Mathf.SmoothStep(0, 1, Mathf.InverseLerp(2, 14, height));   // 1 in full day
            float turn = Mathf.Lerp(-90, 90, (hour - Sunrise) / (Sunset - Sunrise));
            IsNight = height < 3;
            bool moon = height < -3;
            // east in the morning, south at noon, west in the evening; a fixed moon replaces the sun at night
            sun.transform.rotation = moon ? Quaternion.Euler(55, 30, 0) : Quaternion.Euler(Mathf.Max(3, height), turn, 0);
            sun.color = moon ? new Color(0.6f, 0.7f, 1) : Color.Lerp(new Color(1, 0.5f, 0.24f), new Color(1, 0.95f, 0.86f), Mathf.InverseLerp(0, 25, height));
            sun.intensity = moon ? 0.12f * Mathf.InverseLerp(-3, -9, height) : 2.3f * Mathf.InverseLerp(-3, 15, height);

            Color horizon = Mix(new Color(0.035f, 0.036f, 0.055f), new Color(0.44f, 0.36f, 0.36f), new Color(0.52f, 0.57f, 0.68f), dusk, day);
            RenderSettings.ambientSkyColor = Mix(new Color(0.05f, 0.065f, 0.12f), new Color(0.3f, 0.32f, 0.42f), new Color(0.52f, 0.58f, 0.7f), dusk, day);
            RenderSettings.ambientEquatorColor = Mix(new Color(0.055f, 0.06f, 0.09f), new Color(0.34f, 0.28f, 0.27f), new Color(0.5f, 0.52f, 0.56f), dusk, day);
            RenderSettings.ambientGroundColor = Mix(new Color(0.04f, 0.04f, 0.05f), new Color(0.2f, 0.17f, 0.15f), new Color(0.36f, 0.34f, 0.31f), dusk, day);
            RenderSettings.fogColor = horizon;
            if (sky != null)
            {
                sky.SetFloat("_Day", day);
                sky.SetFloat("_PhotoOffset", SunInPhoto - (turn + 180) / 360);      // the sun of the photo follows the light
                sky.SetColor("_Zenith", Color.Lerp(new Color(0.012f, 0.016f, 0.034f), new Color(0.12f, 0.19f, 0.36f), dusk));
                sky.SetColor("_Horizon", horizon);
                sky.SetColor("_Glow", new Color(1.5f, 0.72f, 0.32f) * (moon ? 0 : dusk));
                sky.SetVector("_SunDirection", -sun.transform.forward);
            }
            // a new image takes several frames, and Unity ignores a request made before the end of the previous one
            if (Mathf.Abs(height - reflectedHeight) < ReflectionStep || !IsReady(skyReflections, skyRender) || !IsReady(streetReflections, streetRender)) return;
            reflectedHeight = height;
            skyRender = skyReflections.RenderProbe();
            if (streetReflections != null) streetRender = streetReflections.RenderProbe();
        }

        static bool IsReady(ReflectionProbe probe, int render) => probe == null || render < 0 || probe.IsFinishedRendering(render);

        static Color Mix(Color night, Color dusk, Color day, float duskAmount, float dayAmount) =>
            Color.Lerp(Color.Lerp(night, dusk, duskAmount), day, dayAmount);
    }
}
