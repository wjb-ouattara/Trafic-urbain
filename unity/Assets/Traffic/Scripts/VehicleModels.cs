using System;
using UnityEngine;

namespace Traffic
{
    /// <summary>
    /// Vehicle shapes, prepared by the Traffic > Create Scene menu. Each one fits in a cube of size 1, facing north, so
    /// that it replaces a cube without changing anything else. Its parts are: paint, details, lamps, headlight beam.
    /// </summary>
    [Serializable]
    public class VehicleModels
    {
        public Mesh[] Cars = Array.Empty<Mesh>();
        public Mesh Van, Truck, Motorcycle;
        [Tooltip("Detailed cars; they replace the simple ones when there are some")]
        public RealCar[] RealCars = Array.Empty<RealCar>();

        /// <summary>Null when there is no model: the cube is used.</summary>
        public Mesh For(string type, int number)
        {
            switch (type)
            {
                case "van": return Van;
                case "truck": return Truck;
                case "motorcycle": return Motorcycle;
                default: return Cars.Length > 0 ? Cars[number % Cars.Length] : null;
            }
        }

        /// <summary>Null when this vehicle is not a detailed car.</summary>
        public RealCar RealCarFor(string type, int number) =>
            RealCars.Length == 0 || type == "van" || type == "truck" || type == "motorcycle" ? null : RealCars[number % RealCars.Length];

        /// <summary>Same number for the same vehicle, on every computer.</summary>
        public static int NumberOf(string id)
        {
            uint hash = 2166136261;
            foreach (char c in id) hash = (hash ^ c) * 16777619;
            return (int)(hash >> 8 & 0xFFFF);
        }
    }
}
