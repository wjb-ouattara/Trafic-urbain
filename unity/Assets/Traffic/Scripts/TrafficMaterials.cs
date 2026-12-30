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
        public Material Pavement, Kerb, Paint, Metal, LightBox, LampOff, LampOn, Trunk, Leaves;

        [Header("Detailed buildings")]
        public Material[] Plasters = Array.Empty<Material>();       // as many of each as BuildingStyle says
        public Material[] Accents = Array.Empty<Material>(), Shutters = Array.Empty<Material>(), Roofs = Array.Empty<Material>();
        public Material FacadeStone, WindowFrame, WindowGlass, WindowLit, ShopGlassDay, ShopGlassNight, SignsDay, SignsNight, Awnings, Equipment;

        /// <summary>In the order of the parts of DetailedBuilding.Mesh.</summary>
        public Material[] BuildingParts(BuildingStyle style) => new[]
        {
            Plasters[style.Wall], Accents[style.Accent], FacadeStone, WindowFrame, Shutters[style.Shutters], Awnings, Roofs[style.Roof], Equipment,
        };

        /// <summary>In the order of the parts of DetailedBuilding.Panes.</summary>
        public Material[] BuildingPanes(bool night) => night
            ? new[] { WindowGlass, WindowLit, ShopGlassNight, SignsNight }
            : new[] { WindowGlass, WindowGlass, ShopGlassDay, SignsDay };

        [Header("Twin Center")]
        public Material Cladding;
        public Material CurtainDay, CurtainNight, TwinSignDay, TwinSignNight;

        /// <summary>In the order of the parts of TwinCenter.Walls.</summary>
        public Material[] TwinCenterParts => new[] { Cladding, WindowFrame, Roofs[0] };

        /// <summary>In the order of the parts of TwinCenter.Panes.</summary>
        public Material[] TwinCenterPanes(bool night) => night
            ? new[] { CurtainNight, ShopGlassNight, TwinSignNight, LampOn }
            : new[] { CurtainDay, ShopGlassDay, TwinSignDay, Cladding };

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
