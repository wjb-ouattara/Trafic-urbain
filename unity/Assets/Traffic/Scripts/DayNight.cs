using UnityEngine;

namespace Traffic
{
    /// <summary>Sun, sky and ambient light for the time of day sent by the server.</summary>
    public class DayNight : MonoBehaviour
    {
        const float Sunrise = 6.5f, Sunset = 19;    // hours, about the yearly average in Casablanca
        const float HighestSun = 62;                // degrees

        public Light sun;
        Material sky;

        public bool IsNight { get; private set; }

        void Awake()
        {
            // a copy: changing the original would modify the project file
            if (RenderSettings.skybox != null) RenderSettings.skybox = sky = new Material(RenderSettings.skybox);
        }

        void OnDestroy() => Destroy(sky);

        /// <summary>Height of the sun above the horizon in degrees, negative at night.</summary>
        public static float SunHeight(double clock)
        {
            float hour = (float)(clock / 3600 % 24), day = Sunset - Sunrise;
            if (hour >= Sunrise && hour <= Sunset) return HighestSun * Mathf.Sin(Mathf.PI * (hour - Sunrise) / day);
            return -HighestSun * Mathf.Sin(Mathf.PI * Mathf.Repeat(hour - Sunset, 24) / (24 - day));
        }

        public void Show(double clock)
        {
            float height = SunHeight(clock), hour = (float)(clock / 3600 % 24);
            float light = Mathf.SmoothStep(0, 1, Mathf.InverseLerp(-6, 14, height));    // 0 at night, 1 in full day
            IsNight = height < 3;
            bool moon = height < -3;
            // east in the morning, south at noon, west in the evening; a fixed moon replaces the sun at night
            sun.transform.rotation = moon ? Quaternion.Euler(55, 30, 0)
                : Quaternion.Euler(Mathf.Max(3, height), Mathf.Lerp(-90, 90, (hour - Sunrise) / (Sunset - Sunrise)), 0);
            sun.color = moon ? new Color(0.6f, 0.7f, 1) : Color.Lerp(new Color(1, 0.55f, 0.3f), new Color(1, 0.96f, 0.88f), Mathf.InverseLerp(0, 25, height));
            sun.intensity = moon ? 0.12f * Mathf.InverseLerp(-3, -9, height) : 1.9f * Mathf.InverseLerp(-3, 15, height);
            RenderSettings.ambientLight = Color.Lerp(new Color(0.07f, 0.09f, 0.16f), new Color(0.55f, 0.6f, 0.68f), light);
            if (sky != null) sky.SetFloat("_Exposure", Mathf.Lerp(0.05f, 1.1f, light));
        }
    }
}
