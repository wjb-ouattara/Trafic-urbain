using System;
using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>A detailed car, prepared by CarBuilder. Its shape fits the same cube of size 1 as the simple models.</summary>
    [Serializable]
    public class RealCar
    {
        /// <summary>Order of the parts in the shape. The last two are only drawn at night.</summary>
        public const int PaintPart = 0, BodyPart = 1, InteriorPart = 2, GlassPart = 3, LampsPart = 4, BeamPart = 5, PartCount = 6;

        public Mesh Shape;
        public Material[] Paints = Array.Empty<Material>();
        public Material Crashed, Body, Interior, Glass;

        readonly Dictionary<(Material, bool), Material[]> known = new Dictionary<(Material, bool), Material[]>();

        /// <summary>The number chooses the colour: a car always keeps the same one. Red is only for crashed cars.</summary>
        public Material[] MaterialsFor(int number, bool crashed, bool night, TrafficMaterials shared)
        {
            Material paint = crashed ? Crashed : Paints[number % Paints.Length];
            if (!known.TryGetValue((paint, night), out Material[] parts))
            {
                parts = night
                    ? new[] { paint, Body, Interior, Glass, shared.VehicleLampsNight, shared.HeadlightBeam }
                    : new[] { paint, Body, Interior, Glass };
                known.Add((paint, night), parts);
            }
            return parts;
        }
    }
}
