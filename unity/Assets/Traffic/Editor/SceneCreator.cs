using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Traffic.EditorTools
{
    /// <summary>Menu Traffic > Create Scene: builds the whole scene, so that nothing has to be wired by hand.</summary>
    public static class SceneCreator
    {
        public const string Root = "Assets/Traffic";
        const string ScenePath = Root + "/Scenes/City.unity";

        [MenuItem("Traffic/Create Scene")]
        public static void CreateFromMenu()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            if (File.Exists(ScenePath) && !EditorUtility.DisplayDialog("Recréer la scène ?",
                    "La scène City existe déjà. Vos modifications dans cette scène seront perdues.", "Recréer", "Annuler"))
                return;
            Create();
        }

        public static void Create()
        {
            Directory.CreateDirectory(Root + "/Scenes");
            Directory.CreateDirectory(Root + "/Materials");
            AssetDatabase.Refresh();
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            var sun = new GameObject("Sun", typeof(Light)).GetComponent<Light>();
            sun.type = LightType.Directional;
            sun.color = new Color(1, 0.96f, 0.88f);
            sun.intensity = 1.3f;
            sun.shadows = LightShadows.Soft;
            sun.transform.rotation = Quaternion.Euler(50, -35, 0);
            RenderSettings.sun = sun;
            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = new Color(0.45f, 0.5f, 0.58f);
            RenderSettings.skybox = Sky();
            var effects = new GameObject("Effects", typeof(Volume)).GetComponent<Volume>();
            effects.sharedProfile = Effects();

            var camera = new GameObject("Main Camera", typeof(Camera), typeof(CityCamera)) { tag = "MainCamera" };
            var lens = camera.GetComponent<Camera>();
            lens.clearFlags = CameraClearFlags.Skybox;
            lens.GetUniversalAdditionalCameraData().renderPostProcessing = true;
            lens.nearClipPlane = 1;
            lens.farClipPlane = 8000;
            lens.fieldOfView = 50;

            var traffic = new GameObject("Traffic", typeof(TrafficScene), typeof(StatusPanel), typeof(TrafficControls), typeof(DayNight)).GetComponent<TrafficScene>();
            traffic.cityCamera = camera.GetComponent<CityCamera>();
            traffic.dayNight = traffic.GetComponent<DayNight>();
            traffic.dayNight.sun = sun;
            traffic.models = VehicleModelBuilder.Build();
            traffic.sphere = Resources.GetBuiltinResource<Mesh>("Sphere.fbx");
            traffic.cube = Resources.GetBuiltinResource<Mesh>("Cube.fbx");
            traffic.materials = new TrafficMaterials
            {
                Ground = Matte("Ground", 0.55f, 0.57f, 0.53f),
                Road = Matte("Road", 0.2f, 0.22f, 0.25f),
                Junction = Matte("Junction", 0.25f, 0.27f, 0.3f),
                Building = Matte("Building", 0.86f, 0.82f, 0.74f),
                Car = Matte("Car", 0.2f, 0.5f, 0.95f),
                Van = Matte("Van", 0.95f, 0.95f, 0.95f),
                Motorcycle = Matte("Motorcycle", 0.75f, 0.35f, 0.9f),
                Truck = Matte("Truck", 0.95f, 0.6f, 0.15f),
                Red = Bright("Red", 1, 0.08f, 0.1f),
                Yellow = Bright("Yellow", 1, 0.78f, 0.1f),
                Green = Bright("Green", 0.1f, 0.9f, 0.35f),
                Sensor = Bright("Sensor", 0.1f, 0.85f, 1),
                FailedSensor = Bright("Failed Sensor", 0.05f, 0.05f, 0.07f),
                Highlight = SeeThrough("Highlight", 1, 0.3f, 0.65f, 0.55f),

                CarPaints = new[]
                {
                    Glossy("Paint White", 0.92f, 0.92f, 0.9f), Glossy("Paint Silver", 0.6f, 0.62f, 0.65f), Glossy("Paint Grey", 0.3f, 0.32f, 0.35f),
                    Glossy("Paint Black", 0.07f, 0.07f, 0.09f), Glossy("Paint Blue", 0.12f, 0.27f, 0.55f), Glossy("Paint Beige", 0.7f, 0.62f, 0.48f),
                },
                VehicleDetails = Textured(Matte("Vehicle Details", 1, 1, 1), AssetDatabase.LoadAssetAtPath<Texture2D>(Root + "/Models/Kenney/Textures/colormap.png")),
                VehicleLampsDay = Textured(Bright("Vehicle Lamps Day", 0.75f, 0.75f, 0.75f), TextureBuilder.Lamps()),
                VehicleLampsNight = Textured(Bright("Vehicle Lamps Night", 3, 3, 3), TextureBuilder.Lamps()),
                HeadlightBeam = Additive(Textured(Bright("Headlight Beam", 0.5f, 0.47f, 0.4f), TextureBuilder.Beam())),

                Pavement = Matte("Pavement", 0.62f, 0.59f, 0.55f),
                Kerb = Matte("Kerb", 0.78f, 0.77f, 0.74f),
                Paint = Matte("Road Paint", 0.9f, 0.9f, 0.88f),
                Metal = Matte("Metal", 0.3f, 0.33f, 0.35f),
                LightBox = Matte("Light Box", 0.05f, 0.05f, 0.06f),
                LampOff = Matte("Lamp Off", 0.85f, 0.85f, 0.82f),
                LampOn = Bright("Lamp On", 4, 3.1f, 2),
                Trunk = Matte("Trunk", 0.45f, 0.35f, 0.25f),
                Leaves = Matte("Leaves", 0.2f, 0.42f, 0.18f),
                FacadeDay = Textured(Matte("Facade Day", 1, 1, 1), TextureBuilder.Facade()),
                FacadeNight = Lit(Textured(Matte("Facade Night", 1, 1, 1), TextureBuilder.Facade()), TextureBuilder.FacadeLights()),
            };
            EditorSceneManager.SaveScene(scene, ScenePath);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
            AssetDatabase.SaveAssets();
            Debug.Log("Scene created: " + ScenePath);
        }

        static Material Matte(string name, float r, float g, float b)
        {
            Material material = LoadOrCreate(name, "Universal Render Pipeline/Lit", new Color(r, g, b));
            material.SetFloat("_Smoothness", 0.1f);
            return material;
        }

        static Material Glossy(string name, float r, float g, float b)
        {
            Material material = Matte(name, r, g, b);
            material.SetFloat("_Smoothness", 0.65f);
            return material;
        }

        static Material Textured(Material material, Texture2D texture)
        {
            material.SetTexture("_BaseMap", texture);
            return material;
        }

        /// <summary>The bright places of the texture shine at night.</summary>
        static Material Lit(Material material, Texture2D lights)
        {
            material.EnableKeyword("_EMISSION");
            material.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
            material.SetTexture("_EmissionMap", lights);
            material.SetColor("_EmissionColor", Color.white * 1.2f);
            return material;
        }

        /// <summary>Adds its light to what is behind it.</summary>
        static Material Additive(Material material)
        {
            material.SetFloat("_Surface", 1);
            material.SetFloat("_Blend", 2);
            material.SetFloat("_SrcBlend", (float)BlendMode.One);
            material.SetFloat("_DstBlend", (float)BlendMode.One);
            material.SetFloat("_ZWrite", 0);
            material.SetOverrideTag("RenderType", "Transparent");
            material.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            material.renderQueue = (int)RenderQueue.Transparent;
            return material;
        }

        static Material Sky()
        {
            const string path = Root + "/Materials/Sky.mat";
            var sky = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (sky == null) AssetDatabase.CreateAsset(sky = new Material(Shader.Find("Skybox/Procedural")), path);
            sky.SetFloat("_SunDisk", 0);
            sky.SetFloat("_AtmosphereThickness", 0.8f);
            sky.SetColor("_GroundColor", new Color(0.5f, 0.52f, 0.52f));
            EditorUtility.SetDirty(sky);
            return sky;
        }

        /// <summary>A light glow around lamps, and softer highlights.</summary>
        static VolumeProfile Effects()
        {
            const string path = Root + "/Materials/Effects.asset";
            var profile = AssetDatabase.LoadAssetAtPath<VolumeProfile>(path);
            if (profile != null) return profile;
            profile = ScriptableObject.CreateInstance<VolumeProfile>();
            AssetDatabase.CreateAsset(profile, path);
            var bloom = profile.Add<Bloom>();
            bloom.threshold.Override(1.1f);
            bloom.intensity.Override(0.5f);
            bloom.scatter.Override(0.6f);
            profile.Add<Tonemapping>().mode.Override(TonemappingMode.Neutral);
            foreach (VolumeComponent effect in profile.components) AssetDatabase.AddObjectToAsset(effect, profile);
            EditorUtility.SetDirty(profile);
            return profile;
        }

        /// <summary>Same colour in the light and in the shade.</summary>
        static Material Bright(string name, float r, float g, float b) =>
            LoadOrCreate(name, "Universal Render Pipeline/Unlit", new Color(r, g, b));

        static Material SeeThrough(string name, float r, float g, float b, float opacity)
        {
            Material material = LoadOrCreate(name, "Universal Render Pipeline/Unlit", new Color(r, g, b, opacity));
            material.SetFloat("_Surface", 1);       // what the "Transparent" choice of the inspector sets
            material.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
            material.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
            material.SetFloat("_ZWrite", 0);
            material.SetOverrideTag("RenderType", "Transparent");
            material.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            material.renderQueue = (int)RenderQueue.Transparent;
            return material;
        }

        static Material LoadOrCreate(string name, string shader, Color color)
        {
            string path = $"{Root}/Materials/{name}.mat";
            var material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (material == null)
            {
                material = new Material(Shader.Find(shader));
                AssetDatabase.CreateAsset(material, path);
            }
            material.SetColor("_BaseColor", color);
            material.enableInstancing = true;
            EditorUtility.SetDirty(material);
            return material;
        }
    }
}
