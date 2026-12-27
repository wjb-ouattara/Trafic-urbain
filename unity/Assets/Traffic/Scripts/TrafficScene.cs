using UnityEngine;

namespace Traffic
{
    /// <summary>
    /// Displays the city computed by the Python server. Read only: nothing here changes the simulation.
    /// </summary>
    public class TrafficScene : MonoBehaviour
    {
        [Tooltip("Address of the Python server")]
        public string serverAddress = "localhost:8001";
        public Mesh cube;
        public TrafficMaterials materials;
        public OverviewCamera overviewCamera;

        const float RealSizeDistance = 350;     // vehicles are enlarged when the camera is further than this

        TrafficConnection connection;
        string loggedError;
        GeoConverter geo;
        GameObject city;
        VehicleView vehicles;
        SignalView signals;
        double previousTime;
        float receivedAt, frameInterval = 0.5f;

        public bool Connected => connection != null && connection.Connected;
        public TrafficFrame Frame { get; private set; }
        public VehicleView Vehicles => vehicles;

        // 0 when a frame arrives, 1 when the next one is expected
        float Progress => Mathf.Clamp01((Time.realtimeSinceStartup - receivedAt) / frameInterval);

        void OnEnable()
        {
            Application.runInBackground = true;
            vehicles ??= new VehicleView(new GameObject("Vehicles").transform, cube, materials);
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
            if (frame != null && geo != null) Show(frame);
            vehicles.Move(Progress, Mathf.Max(1, overviewCamera.distance / RealSizeDistance));
            LogConnectionChanges();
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
            if (Frame == null || frame.Time < previousTime) vehicles.Clear();       // first frame or restart
            else frameInterval = Mathf.Clamp(0.7f * frameInterval + 0.3f * (now - receivedAt), 0.06f, 1);
            vehicles.Show(frame.Vehicles, geo, progress);
            signals.Show(frame, geo);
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
            vehicles.Clear();
            Frame = null;
            geo = GeoConverter.ForCity(map);
            city = new GameObject("City");
            AddPart("Roads", CityMeshes.Roads(map, geo), materials.Road);
            AddPart("Junctions", CityMeshes.Junctions(map, geo), materials.Junction);
            AddPart("Buildings", CityMeshes.Buildings(map, geo), materials.Building);
            Transform ground = AddPart("Ground", cube, materials.Ground);
            ground.localScale = new Vector3(geo.Size.x + 1000, 1, geo.Size.y + 1000);
            ground.position = Vector3.down * 0.5f;
            overviewCamera.Frame(geo.Size);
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
