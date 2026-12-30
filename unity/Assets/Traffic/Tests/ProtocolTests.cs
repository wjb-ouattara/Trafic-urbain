using Newtonsoft.Json;
using NUnit.Framework;

namespace Traffic.Tests
{
    public class ProtocolTests
    {
        // shortened copy of a real message, plus one unknown field
        const string Frame = @"{""type"":""frame"",""t"":61.5,""vehicles"":[[""12"",-7.63,33.58,90,42,""van""],
            [""13"",-7.64,33.59,0,0,""accident"",""added later""]],""flow"":[-1.0,0.5],
            ""traffic_lights"":[[-7.63,33.58,""G""],[-7.63,33.58,""r""]],
            ""accidents"":[{""lon"":-7.64,""lat"":33.59,""name"":""x"",""duration"":600,""started_at"":null}],
            ""sensors"":{""a"":[null,0,60.0]},""failed_sensors"":[],
            ""stats"":{""vehicles"":2,""mean_speed_kmh"":21.5,""stopped"":1},""speed"":1,""actual_speed"":1.0,
            ""paused"":false,""scenario"":null,""clock"":25261.5,""finished"":false,""scenario_id"":""demo_accident"",
            ""junction"":{""now"":{""t"":60,""stopped"":97.6,""queue_m"":218,""speed_kmh"":null,""wait_s"":426},
                ""reference"":{""t"":60,""stopped"":5.2,""queue_m"":30,""speed_kmh"":31.0,""wait_s"":4},""reference_state"":""ready""},""new_field"":[1,2]}";

        [Test]
        public void ReadsAFrame()
        {
            var frame = JsonConvert.DeserializeObject<TrafficFrame>(Frame);
            Assert.AreEqual(61.5, frame.Time);
            Assert.AreEqual(2, frame.Vehicles.Length);
            Assert.AreEqual("12", frame.Vehicles[0].Id);
            Assert.AreEqual(-7.63, frame.Vehicles[0].Lon);
            Assert.AreEqual(90, frame.Vehicles[0].Angle);
            Assert.AreEqual("van", frame.Vehicles[0].Type);
            Assert.AreEqual("accident", frame.Vehicles[1].Type);
            Assert.AreEqual('r', frame.TrafficLights[1].State);
            Assert.IsNull(frame.Accidents[0].StartedAt);
            Assert.AreEqual(1, frame.Stats.Stopped);
        }

        [Test]
        public void DescribesTheJunction()
        {
            JunctionState junction = JsonConvert.DeserializeObject<TrafficFrame>(Frame).Junction;
            string text = StatusPanel.DescribeJunction(junction);
            StringAssert.Contains("98 voitures à l'arrêt, file 218 m", text);
            StringAssert.Contains("attente 7 min 06", text);
            StringAssert.Contains("92 à l'arrêt de plus que sans accident", text);
            junction.Reference = null;      // no fair comparison
            StringAssert.DoesNotContain("sans accident", StatusPanel.DescribeJunction(junction));
            Assert.AreEqual("", StatusPanel.DescribeJunction(null));
        }

        [Test]
        public void DescribesTheState()
        {
            var frame = JsonConvert.DeserializeObject<TrafficFrame>(Frame);
            Assert.AreEqual("07:01:01", StatusPanel.FormatClock(frame.Clock));
            StringAssert.StartsWith("Simulation libre", StatusPanel.Describe(frame, true, "host"));
            StringAssert.Contains("21,5 km/h", StatusPanel.Describe(frame, true, "host"));
            StringAssert.StartsWith("Pas de connexion à host", StatusPanel.Describe(frame, false, "host"));
        }
    }
}
