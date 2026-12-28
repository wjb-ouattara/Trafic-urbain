using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>Traffic lights at the stop lines, and a tall mast above each accident.</summary>
    public class SignalView
    {
        readonly ObjectPool lightPool, accidentPool;
        readonly Mesh cube, lens;
        readonly TrafficMaterials materials;
        readonly List<MeshRenderer> lights = new List<MeshRenderer>(), accidents = new List<MeshRenderer>();
        readonly Dictionary<(double, double), int> stack = new Dictionary<(double, double), int>();

        public SignalView(Transform parent, Mesh cube, Mesh lens, TrafficMaterials materials)
        {
            this.cube = cube;
            this.lens = lens;
            lightPool = new ObjectPool(parent, "Traffic light", cube);
            accidentPool = new ObjectPool(parent, "Accident", cube);
            this.materials = materials;
        }

        /// <summary>showcase, if any, has real masts for some of the lights.</summary>
        public void Show(TrafficFrame frame, GeoConverter geo, Showcase showcase)
        {
            Resize(lights, frame.TrafficLights.Length, lightPool);
            stack.Clear();
            for (int i = 0; i < lights.Count; i++)
            {
                LightState light = frame.TrafficLights[i];
                // a lane may have one light per direction (straight on, left...): pile them up
                stack.TryGetValue((light.Lon, light.Lat), out int level);
                stack[(light.Lon, light.Lat)] = level + 1;
                Transform item = lights[i].transform;
                bool onMast = false;
                if (showcase != null && showcase.TryGetLens(i, light.State, out Vector3 position, out Quaternion rotation))
                {
                    onMast = true;
                    item.SetPositionAndRotation(position, rotation);
                    item.localScale = new Vector3(0.32f, 0.32f, 0.1f);
                }
                else
                {
                    item.SetPositionAndRotation(geo.ToWorld(light.Lon, light.Lat, 4 + level * 1.1f), Quaternion.identity);
                    item.localScale = Vector3.one;
                }
                lights[i].GetComponent<MeshFilter>().sharedMesh = onMast ? lens : cube;
                lights[i].sharedMaterial = materials.ForLight(light.State);
            }
            Resize(accidents, frame.Accidents.Length, accidentPool);
            for (int i = 0; i < accidents.Count; i++)
            {
                AccidentState accident = frame.Accidents[i];
                accidents[i].transform.position = geo.ToWorld(accident.Lon, accident.Lat, 40);
                accidents[i].transform.localScale = new Vector3(1.5f, 70, 1.5f);
                accidents[i].sharedMaterial = accident.StartedAt == null ? materials.Yellow : materials.Red;
            }
        }

        static void Resize(List<MeshRenderer> items, int count, ObjectPool pool)
        {
            while (items.Count < count) items.Add(pool.Take());
            while (items.Count > count)
            {
                pool.Release(items[items.Count - 1]);
                items.RemoveAt(items.Count - 1);
            }
        }
    }
}
