using System;
using Newtonsoft.Json;

namespace Traffic
{
    // Messages sent by the Python server. The field names are described in docs/protocol.md.
    // Fields that Unity does not display yet are simply not declared: they are ignored when reading.

    public class CityMap
    {
        [JsonProperty("roads")] public Road[] Roads = Array.Empty<Road>();
        [JsonProperty("junctions")] public double[][][] Junctions = Array.Empty<double[][]>();
        [JsonProperty("buildings")] public Building[] Buildings = Array.Empty<Building>();
    }

    public class Road
    {
        [JsonProperty("id")] public string Id;
        [JsonProperty("path")] public double[][] Path;      // [lon, lat] points
        [JsonProperty("lanes")] public int Lanes;
    }

    public class Building
    {
        [JsonProperty("footprint")] public double[][] Footprint;
        [JsonProperty("height")] public float Height;
    }

    public class TrafficFrame
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("t")] public double Time;
        [JsonProperty("clock")] public double Clock;
        [JsonProperty("scenario")] public string Scenario;
        [JsonProperty("paused")] public bool Paused;
        [JsonProperty("finished")] public bool Finished;
        [JsonProperty("actual_speed")] public float ActualSpeed;
        [JsonProperty("vehicles")] public VehicleState[] Vehicles = Array.Empty<VehicleState>();
        [JsonProperty("traffic_lights")] public LightState[] TrafficLights = Array.Empty<LightState>();
        [JsonProperty("accidents")] public AccidentState[] Accidents = Array.Empty<AccidentState>();
        [JsonProperty("stats")] public Statistics Stats = new Statistics();
    }

    public class Statistics
    {
        [JsonProperty("vehicles")] public int Vehicles;
        [JsonProperty("mean_speed_kmh")] public float MeanSpeedKmh;
        [JsonProperty("stopped")] public int Stopped;
    }

    public class AccidentState
    {
        [JsonProperty("lon")] public double Lon;
        [JsonProperty("lat")] public double Lat;
        [JsonProperty("started_at")] public double? StartedAt;     // null: waiting for the vehicle to stop
    }

    /// <summary>Sent as [id, lon, lat, angle, speed_kmh, type].</summary>
    [JsonConverter(typeof(VehicleConverter))]
    public struct VehicleState
    {
        public string Id;
        public double Lon, Lat;
        public float Angle;         // degrees, 0 = north, clockwise
        public string Type;
    }

    /// <summary>Sent as [lon, lat, state].</summary>
    [JsonConverter(typeof(LightConverter))]
    public struct LightState
    {
        public double Lon, Lat;
        public char State;          // SUMO letter: G or g green, y yellow, r red...
    }

    public class VehicleConverter : ArrayConverter<VehicleState>
    {
        protected override VehicleState ReadItems(JsonReader reader)
        {
            var vehicle = new VehicleState
            {
                Id = reader.ReadAsString(),
                Lon = Number(reader),
                Lat = Number(reader),
                Angle = (float)Number(reader),
            };
            Number(reader);         // speed, not displayed yet
            vehicle.Type = reader.ReadAsString();
            return vehicle;
        }
    }

    public class LightConverter : ArrayConverter<LightState>
    {
        protected override LightState ReadItems(JsonReader reader)
        {
            return new LightState { Lon = Number(reader), Lat = Number(reader), State = reader.ReadAsString()[0] };
        }
    }

    /// <summary>Reads a compact JSON array into a structure.</summary>
    public abstract class ArrayConverter<T> : JsonConverter<T>
    {
        protected abstract T ReadItems(JsonReader reader);

        protected static double Number(JsonReader reader)
        {
            return reader.ReadAsDouble() ?? throw new JsonSerializationException("Number expected at " + reader.Path);
        }

        public override T ReadJson(JsonReader reader, Type type, T existing, bool hasExisting, JsonSerializer serializer)
        {
            T value = ReadItems(reader);
            while (reader.TokenType != JsonToken.EndArray)      // tolerate fields added later by the server
                if (!reader.Read()) throw new JsonSerializationException("Unfinished array at " + reader.Path);
            return value;
        }

        public override bool CanWrite => false;
        public override void WriteJson(JsonWriter writer, T value, JsonSerializer serializer) => throw new NotSupportedException();
    }
}
