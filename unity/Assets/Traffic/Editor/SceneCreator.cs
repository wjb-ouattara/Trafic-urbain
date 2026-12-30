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
        public const string ScenePath = Root + "/Scenes/City.unity";

        static readonly (string name, Color colour)[] CarPaints =
        {
            ("Paint White", new Color(0.92f, 0.92f, 0.9f)), ("Paint Silver", new Color(0.6f, 0.62f, 0.65f)), ("Paint Grey", new Color(0.3f, 0.32f, 0.35f)),
            ("Paint Black", new Color(0.07f, 0.07f, 0.09f)), ("Paint Blue", new Color(0.12f, 0.27f, 0.55f)), ("Paint Beige", new Color(0.7f, 0.62f, 0.48f)),
        };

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
            RenderSettings.ambientMode = AmbientMode.Trilight;      // DayNight sets the colours
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogDensity = 0.00016f;                   // a light haze: 7 % at 1.7 km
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
            traffic.models.RealCars = CarBuilder.Build(CarPaints);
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

                CarPaints = System.Array.ConvertAll(CarPaints, p => Glossy(p.name, p.colour.r, p.colour.g, p.colour.b)),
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

                Plasters = new[]
                {
                    Plastered("Plaster White", 1.45f, 1.45f, 1.42f), Plastered("Plaster Cream", 1.42f, 1.33f, 1.12f), Plastered("Plaster Grey", 1.05f, 1.1f, 1.15f),
                    Plastered("Plaster Sand", 1.3f, 1.2f, 1.03f), Plastered("Plaster Pale", 1.38f, 1.4f, 1.46f),
                },
                Accents = new[]
                {
                    Plastered("Accent Ochre", 1.12f, 0.98f, 0.8f), Plastered("Accent White", 1.5f, 1.5f, 1.48f),
                    Plastered("Accent Slate", 0.5f, 0.55f, 0.62f), Plastered("Accent Brown", 0.72f, 0.58f, 0.46f),
                },
                FacadeStone = Relief(Matte("Facade Stone", 0.95f, 1.06f, 1.2f), "preconcrete_wall_001_long", 3.5f, 1),
                WindowFrame = Satin("Window Frame", 0.09f, 0.1f, 0.115f, 0.55f),
                WindowGlass = Glass(Textured(Matte("Window Glass", 0.6f, 0.68f, 0.76f), TextureBuilder.Rooms())),
                WindowLit = Lit(Glass(Textured(Matte("Window Lit", 0.6f, 0.6f, 0.6f), TextureBuilder.Rooms())), TextureBuilder.Rooms(), new Color(2.6f, 1.75f, 0.95f)),
                ShopGlassDay = Lit(Glass(Textured(Matte("Shop Glass Day", 0.9f, 0.9f, 0.9f), TextureBuilder.Shops())), TextureBuilder.Shops(), new Color(0.25f, 0.23f, 0.2f)),
                ShopGlassNight = Lit(Glass(Textured(Matte("Shop Glass Night", 0.9f, 0.9f, 0.9f), TextureBuilder.Shops())), TextureBuilder.Shops(), new Color(2.3f, 1.9f, 1.4f)),
                SignsDay = Textured(Satin("Signs Day", 1, 1, 1, 0.35f), Signs()),
                SignsNight = Lit(Textured(Satin("Signs Night", 1, 1, 1, 0.35f), Signs()), Signs(), new Color(1.3f, 1.3f, 1.3f)),
                Shutters = new[]
                {
                    Satin("Shutters White", 0.86f, 0.85f, 0.81f, 0.3f), Satin("Shutters Brown", 0.33f, 0.23f, 0.16f, 0.3f),
                    Satin("Shutters Green", 0.2f, 0.34f, 0.28f, 0.3f), Satin("Shutters Blue", 0.3f, 0.42f, 0.52f, 0.3f),
                },
                Awnings = Textured(Matte("Awnings", 1, 1, 1), TextureBuilder.Cloths()),
                Roofs = new[]
                {
                    Relief(Matte("Roof Concrete", 1.25f, 1.32f, 1.38f), "plastered_wall_03", 4, 1), Relief(Matte("Roof Light", 1.6f, 1.72f, 1.82f), "plastered_wall_03", 5, 1),
                },
                Equipment = Satin("Roof Equipment", 0.8f, 0.8f, 0.78f, 0.4f),

                Cladding = Satin("Cladding", 0.8f, 0.77f, 0.72f, 0.35f),
                CurtainDay = Mirror(Textured(Matte("Curtain Day", 1, 1, 1), TextureBuilder.Curtain())),
                CurtainNight = Lit(Mirror(Textured(Matte("Curtain Night", 1, 1, 1), TextureBuilder.Curtain())), TextureBuilder.CurtainLights(), new Color(1.9f, 1.9f, 1.9f)),
                TwinSignDay = Lit(Textured(Satin("Twin Sign Day", 1, 1, 1, 0.3f), TwinSign()), TwinSign(), new Color(0.4f, 0.4f, 0.4f)),
                TwinSignNight = Lit(Textured(Satin("Twin Sign Night", 1, 1, 1, 0.3f), TwinSign()), TwinSign(), new Color(2.4f, 2.1f, 1.7f)),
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
            material.SetFloat("_Smoothness", 0.88f);
            material.SetFloat("_Metallic", 0.25f);
            return material;
        }

        static Material Satin(string name, float r, float g, float b, float smoothness)
        {
            Material material = Matte(name, r, g, b);
            material.SetFloat("_Smoothness", smoothness);
            return material;
        }

        static Material Plastered(string name, float r, float g, float b) => Relief(Matte(name, r, g, b), "plastered_wall", 3, 0.7f);

        /// <summary>Colour and relief of a Poly Haven texture; size: metres covered by the image.</summary>
        static Material Relief(Material material, string texture, float size, float strength)
        {
            string path = $"{Root}/Textures/PolyHaven/{texture}";
            material.SetTexture("_BaseMap", Photo(path + "_diff_1k.jpg", TextureImporterType.Default));
            material.SetTexture("_BumpMap", Photo(path + "_nor_gl_1k.jpg", TextureImporterType.NormalMap));
            material.SetTextureScale("_BaseMap", Vector2.one / size);       // the relief follows the same scale
            material.SetFloat("_BumpScale", strength);
            material.EnableKeyword("_NORMALMAP");
            return material;
        }

        static Texture2D Photo(string path, TextureImporterType type)
        {
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            if (importer.textureType != type || importer.anisoLevel != 8)
            {
                importer.textureType = type;
                importer.anisoLevel = 8;
                importer.SaveAndReimport();
            }
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        static Texture2D TwinSign() => Photo(Root + "/Textures/Twin Center Sign.png", TextureImporterType.Default);

        static Texture2D Signs() => Photo(Root + "/Textures/Shop Signs.png", TextureImporterType.Default);

        /// <summary>Glass of an office tower: half a mirror.</summary>
        static Material Mirror(Material material)
        {
            Glass(material).SetColor("_SpecColor", new Color(0.5f, 0.54f, 0.58f));
            return material;
        }

        /// <summary>Reflects the sky and the street more than plain paint does.</summary>
        static Material Glass(Material material)
        {
            material.SetFloat("_Smoothness", 0.94f);
            material.SetFloat("_WorkflowMode", 0);
            material.SetColor("_SpecColor", new Color(0.32f, 0.33f, 0.35f));
            material.EnableKeyword("_SPECULAR_SETUP");
            return material;
        }

        static Material Textured(Material material, Texture2D texture)
        {
            material.SetTexture("_BaseMap", texture);
            return material;
        }

        /// <summary>The bright places of the texture shine at night.</summary>
        static Material Lit(Material material, Texture2D lights) => Lit(material, lights, Color.white * 1.2f);

        static Material Lit(Material material, Texture2D lights, Color strength)
        {
            material.EnableKeyword("_EMISSION");
            material.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
            material.SetTexture("_EmissionMap", lights);
            material.SetColor("_EmissionColor", strength);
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
            if (sky == null) AssetDatabase.CreateAsset(sky = new Material(Shader.Find("Traffic/Sky")), path);
            sky.shader = Shader.Find("Traffic/Sky");
            sky.SetTexture("_Photo", SkyPhoto());
            EditorUtility.SetDirty(sky);
            return sky;
        }

        /// <summary>The Poly Haven photo keeps its full brightness range and its details.</summary>
        static Texture2D SkyPhoto()
        {
            const string path = Root + "/Textures/PolyHaven/kloofendal_48d_partly_cloudy_puresky_4k.hdr";
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            if (importer.maxTextureSize != 4096 || importer.mipmapEnabled)
            {
                importer.maxTextureSize = 4096;
                importer.mipmapEnabled = false;
                importer.npotScale = TextureImporterNPOTScale.None;
                importer.wrapModeU = TextureWrapMode.Repeat;
                importer.wrapModeV = TextureWrapMode.Clamp;
                importer.textureCompression = TextureImporterCompression.CompressedHQ;
                importer.SaveAndReimport();
            }
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        /// <summary>A light glow around lamps, softer highlights and a little more contrast.</summary>
        static VolumeProfile Effects()
        {
            const string path = Root + "/Materials/Effects.asset";
            var profile = AssetDatabase.LoadAssetAtPath<VolumeProfile>(path);
            if (profile == null) AssetDatabase.CreateAsset(profile = ScriptableObject.CreateInstance<VolumeProfile>(), path);
            var bloom = Effect<Bloom>(profile);
            bloom.threshold.Override(1.1f);
            bloom.intensity.Override(0.5f);
            bloom.scatter.Override(0.6f);
            Effect<Tonemapping>(profile).mode.Override(TonemappingMode.Neutral);
            var colours = Effect<ColorAdjustments>(profile);
            colours.contrast.Override(14);
            colours.saturation.Override(6);
            EditorUtility.SetDirty(profile);
            return profile;
        }

        static T Effect<T>(VolumeProfile profile) where T : VolumeComponent
        {
            if (profile.TryGet(out T effect)) return effect;
            effect = profile.Add<T>();
            AssetDatabase.AddObjectToAsset(effect, profile);
            return effect;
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
