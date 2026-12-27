using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

namespace Traffic.EditorTools
{
    /// <summary>Menu Traffic > Create Scene: builds the whole scene, so that nothing has to be wired by hand.</summary>
    public static class SceneCreator
    {
        const string Root = "Assets/Traffic", ScenePath = Root + "/Scenes/City.unity";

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

            var camera = new GameObject("Main Camera", typeof(Camera), typeof(CityCamera)) { tag = "MainCamera" };
            var lens = camera.GetComponent<Camera>();
            lens.clearFlags = CameraClearFlags.SolidColor;
            lens.backgroundColor = new Color(0.62f, 0.72f, 0.82f);
            lens.nearClipPlane = 1;
            lens.farClipPlane = 8000;
            lens.fieldOfView = 50;

            var traffic = new GameObject("Traffic", typeof(TrafficScene), typeof(StatusPanel), typeof(TrafficControls)).GetComponent<TrafficScene>();
            traffic.cityCamera = camera.GetComponent<CityCamera>();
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
