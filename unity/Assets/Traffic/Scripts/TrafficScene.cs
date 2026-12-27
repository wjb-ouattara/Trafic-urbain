using UnityEngine;

namespace Traffic
{
    /// <summary>
    /// Displays the city computed by the Python server. The simulation only changes through Send.
    /// </summary>
    public class TrafficScene : MonoBehaviour
    {
        [Tooltip("Address of the Python server")]
        public string serverAddress = "localhost:8001";
        public Mesh cube;
        public TrafficMaterials materials;
        public CityCamera cityCamera;

        const float RealSizeDistance = 350;     // vehicles are enlarged when the camera is further than this

        TrafficConnection connection;
        string loggedError;
        GameObject city;
        SignalView signals;
        StatusPanel panel;
        double previousTime;
        float receivedAt, frameInterval = 0.5f;

        public bool Connected => connection != null && connection.Connected;
        public TrafficFrame Frame { get; private set; }
        public VehicleView Vehicles { get; private set; }
        public SensorView Sensors { get; private set; }
        public RoadPicker Roads { get; private set; }
        public GeoConverter Geo { get; private set; }
        public bool HasCity => city != null;

        /// <summary>Vehicles and sensors are enlarged by this factor when seen from far away.</summary>
        public float DisplayScale => Mathf.Max(1, cityCamera.ViewDistance / RealSizeDistance);

        /// <summary>Send a command to the server; false when disconnected.</summary>
        public bool Send(object command) => connection.Send(command);

        // 0 when a frame arrives, 1 when the next one is expected
        float Progress => Mathf.Clamp01((Time.realtimeSinceStartup - receivedAt) / frameInterval);

        void OnEnable()
        {
            Application.runInBackground = true;
            panel = GetComponent<StatusPanel>();
            Vehicles ??= new VehicleView(new GameObject("Vehicles").transform, cube, materials);
            Sensors ??= new SensorView(new GameObject("Sensors").transform, cube, materials);
            signals ??= new SignalView(new GameObject("Signals").transform, cube, materials);
            connection = new TrafficConnection(serverAddress);
            connection.Start();
        }

        void OnDisable()
        {
            connection.Dispose();
            connection = null;
        }

        void Update()
        {
            CityMap map = connection.TakeMap();
            if (map != null) BuildCity(map);
            TrafficFrame frame = connection.TakeFrame();
            if (frame != null && Geo != null) Show(frame);
            Vehicles.Move(Progress, DisplayScale);
            Sensors.SetScale(DisplayScale);
            FollowVehicle();
            while (connection.TryTakeMessage(out string text)) panel.ShowMessage(StatusPanel.ShortName(text));
            LogConnectionChanges();
        }

        void FollowVehicle()
        {
            string id = cityCamera.FollowedVehicle;
            if (id == null) return;
            if (Vehicles.TryGetPose(id, out Vector3 centre, out float angle)) cityCamera.SetVehiclePose(centre, angle);
            else
            {
                cityCamera.ShowOverview();
                panel.ShowMessage("Le véhicule suivi a quitté la ville");
            }
        }

        void LogConnectionChanges()
        {
            string error = connection.Error;
            if (error != null && error != loggedError) Debug.LogWarning($"Server {serverAddress}: {error}");
            loggedError = error;
        }

        void Show(TrafficFrame frame)
        {
            float progress = Progress, now = Time.realtimeSinceStartup;
            if (Frame == null || frame.Time < previousTime) Vehicles.Clear();       // first frame or restart
            else frameInterval = Mathf.Clamp(0.7f * frameInterval + 0.3f * (now - receivedAt), 0.06f, 1);
            Vehicles.Show(frame.Vehicles, Geo, progress);
            signals.Show(frame, Geo);
            Sensors.Show(frame.FailedSensors);
            previousTime = frame.Time;
            receivedAt = now;
            Frame = frame;
        }

        void BuildCity(CityMap map)
        {
            if (city != null)
            {
                foreach (MeshFilter filter in city.GetComponentsInChildren<MeshFilter>())
                    if (filter.sharedMesh != cube) Destroy(filter.sharedMesh);
                Destroy(city);
            }
            Vehicles.Clear();
            Frame = null;
            Geo = GeoConverter.ForCity(map);
            Roads = new RoadPicker(map, Geo);
            Sensors.Build(map, Geo);
            city = new GameObject("City");
            AddPart("Roads", CityMeshes.Roads(map, Geo), materials.Road);
            AddPart("Junctions", CityMeshes.Junctions(map, Geo), materials.Junction);
            AddPart("Buildings", CityMeshes.Buildings(map, Geo), materials.Building);
            Transform ground = AddPart("Ground", cube, materials.Ground);
            ground.localScale = new Vector3(Geo.Size.x + 1000, 1, Geo.Size.y + 1000);
            ground.position = Vector3.down * 0.5f;
            cityCamera.Frame(Geo.Size);
        }

        Transform AddPart(string partName, Mesh mesh, Material material)
        {
            var part = new GameObject(partName, typeof(MeshFilter), typeof(MeshRenderer));
            part.transform.SetParent(city.transform, false);
            part.GetComponent<MeshFilter>().sharedMesh = mesh;
            part.GetComponent<MeshRenderer>().sharedMaterial = material;
            return part.transform;
        }
    }
}
