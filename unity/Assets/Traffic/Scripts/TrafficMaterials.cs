using System;
using UnityEngine;

namespace Traffic
{
    /// <summary>Materials shared by all objects, filled in by the Traffic > Create Scene menu.</summary>
    [Serializable]
    public class TrafficMaterials
    {
        public Material Ground, Road, Junction, Building;
        public Material Car, Van, Motorcycle, Truck;
        public Material Red, Yellow, Green;
        public Material Sensor, FailedSensor, Highlight;

        public Material ForVehicle(string type)
        {
            switch (type)
            {
                case "van": return Van;
                case "motorcycle": return Motorcycle;
                case "truck": return Truck;
                case "accident": return Red;
                default: return Car;
            }
        }

        public Material ForLight(char state)
        {
            switch (state)
            {
                case 'G': case 'g': return Green;
                case 'y': case 'Y': case 'u': return Yellow;
                default: return Red;
            }
        }
    }
}
