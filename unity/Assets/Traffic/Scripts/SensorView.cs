using System;
using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>One cube per sensor: blue when it works, black when it has failed.</summary>
    public class SensorView
    {
        const float Size = 2;

        readonly ObjectPool pool;
        readonly TrafficMaterials materials;
        readonly Dictionary<string, MeshRenderer> sensors = new Dictionary<string, MeshRenderer>();
        readonly HashSet<string> failed = new HashSet<string>();

        public int Count => sensors.Count;

        public SensorView(Transform parent, Mesh cube, TrafficMaterials materials)
        {
            pool = new ObjectPool(parent, "Sensor", cube);
            this.materials = materials;
        }

        public void Build(CityMap map, GeoConverter geo)
        {
            foreach (MeshRenderer sensor in sensors.Values) pool.Release(sensor);
            sensors.Clear();
            foreach (Sensor sensor in map.Sensors)
            {
                MeshRenderer cube = pool.Take();
                cube.transform.position = geo.ToWorld(sensor.Position[0], sensor.Position[1], Size / 2);
                sensors[sensor.Road] = cube;
            }
            Show(Array.Empty<string>());
        }

        public void Show(string[] failedRoads)
        {
            failed.Clear();
            failed.UnionWith(failedRoads);
            foreach (KeyValuePair<string, MeshRenderer> sensor in sensors)
                sensor.Value.sharedMaterial = failed.Contains(sensor.Key) ? materials.FailedSensor : materials.Sensor;
        }

        public void SetScale(float scale)
        {
            foreach (MeshRenderer sensor in sensors.Values) sensor.transform.localScale = Vector3.one * (Size * scale);
        }

        public bool HasFailed(string road) => failed.Contains(road);

        public Vector3 PositionOf(string road) => sensors[road].transform.position;

        /// <summary>Road of the sensor under the mouse, or null.</summary>
        public string Pick(Ray ray, float margin)
        {
            string best = null;
            float bestDistance = float.MaxValue;
            foreach (KeyValuePair<string, MeshRenderer> sensor in sensors)
            {
                float? distance = CubePicker.Distance(ray, sensor.Value.transform, margin);
                if (distance >= bestDistance || distance == null) continue;
                bestDistance = distance.Value;
                best = sensor.Key;
            }
            return best;
        }
    }
}
