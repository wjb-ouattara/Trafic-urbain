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
        [JsonProperty("sensors")] public Sensor[] Sensors = Array.Empty<Sensor>();
        [JsonProperty("buildings")] public Building[] Buildings = Array.Empty<Building>();
    }

    public class Road
    {
        [JsonProperty("id")] public string Id;
        [JsonProperty("name")] public string Name;
        [JsonProperty("path")] public double[][] Path;      // [lon, lat] points
        [JsonProperty("lanes")] public int Lanes;
    }

    public class Sensor
    {
        [JsonProperty("road")] public string Road;
        [JsonProperty("position")] public double[] Position;
    }

    public class Building
    {
        [JsonProperty("footprint")] public double[][] Footprint;
        [JsonProperty("height")] public float Height;
    }

    /// <summary>Answer to a command, to show to the user.</summary>
    public class ServerMessage
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("text")] public string Text;
    }

    public class TrafficFrame
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("t")] public double Time;
        [JsonProperty("clock")] public double Clock;
        [JsonProperty("scenario")] public string Scenario;
        [JsonProperty("scenario_id")] public string ScenarioId;
        [JsonProperty("paused")] public bool Paused;
        [JsonProperty("finished")] public bool Finished;
        [JsonProperty("actual_speed")] public float ActualSpeed;
        [JsonProperty("vehicles")] public VehicleState[] Vehicles = Array.Empty<VehicleState>();
        [JsonProperty("traffic_lights")] public LightState[] TrafficLights = Array.Empty<LightState>();
        [JsonProperty("accidents")] public AccidentState[] Accidents = Array.Empty<AccidentState>();
        [JsonProperty("failed_sensors")] public string[] FailedSensors = Array.Empty<string>();
        [JsonProperty("stats")] public Statistics Stats = new Statistics();
        [JsonProperty("junction")] public JunctionState Junction;      // null when the city does not have the main junction
    }

    public class Statistics
    {
        [JsonProperty("vehicles")] public int Vehicles;
        [JsonProperty("mean_speed_kmh")] public float MeanSpeedKmh;
        [JsonProperty("stopped")] public int Stopped;
    }

    /// <summary>Figures of the main junction now, and at the same time in the same simulation without any accident.</summary>
    public class JunctionState
    {
        [JsonProperty("now")] public JunctionSample Now;
        [JsonProperty("reference")] public JunctionSample Reference;
        [JsonProperty("reference_state")] public string ReferenceState;
    }

    public class JunctionSample
    {
        [JsonProperty("stopped")] public float Stopped;
        [JsonProperty("queue_m")] public int QueueLength;
        [JsonProperty("speed_kmh")] public float? SpeedKmh;
        [JsonProperty("wait_s")] public int? WaitSeconds;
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
        public float SpeedKmh;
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
            return new VehicleState
            {
                Id = reader.ReadAsString(),
                Lon = Number(reader),
                Lat = Number(reader),
                Angle = (float)Number(reader),
                SpeedKmh = (float)Number(reader),
                Type = reader.ReadAsString(),
            };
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
