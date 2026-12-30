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

        [Header("Vehicle models")]
        public Material[] CarPaints = Array.Empty<Material>();
        public Material VehicleDetails, VehicleLampsDay, VehicleLampsNight, HeadlightBeam;

        [Header("Detailed junction")]
        public Material Pavement, Kerb, Paint, Metal, LightBox, LampOff, LampOn, Trunk, Leaves, FacadeDay, FacadeNight;

        [Header("Detailed buildings")]
        public Material Plaster, PlasterAccent, FacadeStone, WindowFrame, WindowGlass, WindowLit, ShopGlassDay, ShopGlassNight, SignsDay, SignsNight,
            Shutters, Awnings, Roof, Equipment;

        /// <summary>In the order of the parts of DetailedBuilding.</summary>
        public Material[] BuildingParts(bool night) => new[]
        {
            Plaster, PlasterAccent, FacadeStone, WindowFrame, WindowGlass, night ? WindowLit : WindowGlass, night ? ShopGlassNight : ShopGlassDay,
            night ? SignsNight : SignsDay, Shutters, Awnings, Roof, Equipment,
        };

        /// <summary>Cars have various colours, never red: red means accident. A given car always keeps its colour.</summary>
        public Material PaintOf(string type, int number) =>
            type == "car" && CarPaints.Length > 0 ? CarPaints[number % CarPaints.Length] : ForVehicle(type);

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
