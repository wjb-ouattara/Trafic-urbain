using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>One object per vehicle, moved smoothly between two positions sent by the server.</summary>
    public class VehicleView
    {
        const float MaxSmoothDistance = 200;        // beyond, SUMO moved the vehicle itself: jump instead of sliding

        class Vehicle
        {
            public MeshRenderer Renderer;
            public int Number;                      // chooses the model and the colour
            public Material Paint;
            public RealCar Model;                   // null for the simple models
            public string Type;
            public float SpeedKmh;
            public Vector3 Size, From, To;          // positions of the front bumper
            public float FromAngle, ToAngle;
            public int LastFrame;
        }

        readonly ObjectPool pool;
        readonly Mesh cube;
        readonly TrafficMaterials materials;
        readonly VehicleModels models;
        readonly Dictionary<Material, Material[]> dayParts = new Dictionary<Material, Material[]>(), nightParts = new Dictionary<Material, Material[]>();
        bool night;
        readonly Dictionary<string, Vehicle> vehicles = new Dictionary<string, Vehicle>();
        readonly List<string> gone = new List<string>();
        int frameNumber;

        public int Count => vehicles.Count;
        public int CreatedCount => pool.CreatedCount;

        public VehicleView(Transform parent, Mesh cube, TrafficMaterials materials, VehicleModels models = null)
        {
            this.cube = cube;
            this.models = models ?? new VehicleModels();
            pool = new ObjectPool(parent, "Vehicle", cube);
            this.materials = materials;
        }

        /// <summary>Length, width and height in metres.</summary>
        public static Vector3 SizeOf(string type)
        {
            switch (type)
            {
                case "van": return new Vector3(2.1f, 2.5f, 6);
                case "truck": return new Vector3(2.5f, 3.4f, 8);
                case "motorcycle": return new Vector3(0.9f, 1.4f, 2.2f);
                default: return new Vector3(1.9f, 1.5f, 4.6f);
            }
        }

        /// <summary>Set the new targets. progress is how far the current movement went (0 to 1).</summary>
        public void Show(VehicleState[] states, GeoConverter geo, float progress)
        {
            frameNumber++;
            foreach (VehicleState state in states)
            {
                Vector3 target = geo.ToWorld(state.Lon, state.Lat);
                if (!vehicles.TryGetValue(state.Id, out Vehicle vehicle))
                {
                    vehicle = new Vehicle { Renderer = pool.Take(), Number = VehicleModels.NumberOf(state.Id), From = target, FromAngle = state.Angle };
                    vehicles.Add(state.Id, vehicle);
                }
                else
                {
                    vehicle.From = Vector3.Lerp(vehicle.From, vehicle.To, progress);
                    vehicle.FromAngle = Mathf.LerpAngle(vehicle.FromAngle, vehicle.ToAngle, progress);
                    if ((target - vehicle.From).magnitude > MaxSmoothDistance)
                    {
                        vehicle.From = target;
                        vehicle.FromAngle = state.Angle;
                    }
                }
                vehicle.To = target;
                vehicle.ToAngle = state.Angle;
                vehicle.SpeedKmh = state.SpeedKmh;
                vehicle.LastFrame = frameNumber;
                if (vehicle.Type != state.Type)
                {
                    // a crashed vehicle keeps its size: only its colour changes
                    if (state.Type != "accident" || vehicle.Type == null)
                    {
                        vehicle.Size = SizeOf(state.Type);
                        vehicle.Model = models.RealCarFor(state.Type, vehicle.Number);
                        Mesh model = vehicle.Model != null ? vehicle.Model.Shape : models.For(state.Type, vehicle.Number);
                        vehicle.Renderer.GetComponent<MeshFilter>().sharedMesh = model != null ? model : cube;
                    }
                    vehicle.Type = state.Type;
                    vehicle.Paint = materials.PaintOf(state.Type, vehicle.Number / 16);
                    ApplyMaterials(vehicle);
                }
            }
            foreach (KeyValuePair<string, Vehicle> entry in vehicles)
                if (entry.Value.LastFrame != frameNumber) gone.Add(entry.Key);
            foreach (string id in gone)
            {
                pool.Release(vehicles[id].Renderer);
                vehicles.Remove(id);
            }
            gone.Clear();
        }

        void ApplyMaterials(Vehicle vehicle)
        {
            if (vehicle.Model != null)
            {
                vehicle.Renderer.sharedMaterials = vehicle.Model.MaterialsFor(vehicle.Number / 16, vehicle.Type == "accident", night, materials);
                return;
            }
            if (models.Cars.Length == 0)
            {
                vehicle.Renderer.sharedMaterial = vehicle.Paint;
                return;
            }
            Dictionary<Material, Material[]> known = night ? nightParts : dayParts;
            if (!known.TryGetValue(vehicle.Paint, out Material[] parts))
            {
                // by day the beam, which comes last, gets no material: it is not drawn
                parts = night
                    ? new[] { vehicle.Paint, materials.VehicleDetails, materials.VehicleLampsNight, materials.HeadlightBeam }
                    : new[] { vehicle.Paint, materials.VehicleDetails, materials.VehicleLampsDay };
                known.Add(vehicle.Paint, parts);
            }
            vehicle.Renderer.sharedMaterials = parts;
        }

        /// <summary>Switch the headlights of all vehicles.</summary>
        public void SetNight(bool value)
        {
            if (night == value) return;
            night = value;
            foreach (Vehicle vehicle in vehicles.Values) ApplyMaterials(vehicle);
        }

        /// <summary>scale enlarges the vehicles so that they stay visible from far away.</summary>
        public void Move(float progress, float scale = 1)
        {
            foreach (Vehicle vehicle in vehicles.Values)
            {
                Vector3 front = Vector3.Lerp(vehicle.From, vehicle.To, progress);
                Pose(front, Mathf.LerpAngle(vehicle.FromAngle, vehicle.ToAngle, progress), vehicle.Size * scale,
                     out Vector3 centre, out Quaternion rotation);
                vehicle.Renderer.transform.SetPositionAndRotation(centre, rotation);
                vehicle.Renderer.transform.localScale = vehicle.Size * scale;
            }
        }

        /// <summary>
        /// SUMO gives the front bumper, Unity places the centre of the cube.
        /// Both count angles clockwise from the north (Z axis), so the angle can be used as it is.
        /// </summary>
        public static void Pose(Vector3 front, float angle, Vector3 size, out Vector3 centre, out Quaternion rotation)
        {
            rotation = Quaternion.Euler(0, angle, 0);
            centre = front - rotation * Vector3.forward * (size.z / 2) + Vector3.up * (size.y / 2 + 0.2f);
        }

        /// <summary>Id of the vehicle under the mouse, or null.</summary>
        public string Pick(Ray ray, float margin)
        {
            string best = null;
            float bestDistance = float.MaxValue;
            foreach (KeyValuePair<string, Vehicle> entry in vehicles)
            {
                float? distance = CubePicker.Distance(ray, entry.Value.Renderer.transform, margin);
                if (distance >= bestDistance || distance == null) continue;
                bestDistance = distance.Value;
                best = entry.Key;
            }
            return best;
        }

        /// <summary>Displayed position; false when the vehicle has left the city.</summary>
        public bool TryGetPose(string id, out Vector3 centre, out float angle)
        {
            bool found = vehicles.TryGetValue(id, out Vehicle vehicle);
            centre = found ? vehicle.Renderer.transform.position : Vector3.zero;
            angle = found ? vehicle.Renderer.transform.eulerAngles.y : 0;
            return found;
        }

        public bool TryGetState(string id, out string type, out float speedKmh)
        {
            bool found = vehicles.TryGetValue(id, out Vehicle vehicle);
            type = found ? vehicle.Type : null;
            speedKmh = found ? vehicle.SpeedKmh : 0;
            return found;
        }

        public void Clear()
        {
            foreach (Vehicle vehicle in vehicles.Values) pool.Release(vehicle.Renderer);
            vehicles.Clear();
        }
    }
}
