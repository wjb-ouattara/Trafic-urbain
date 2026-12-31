namespace Traffic
{
    /// <summary>
    /// Commands understood by the Python server, in the same format as the web page (see docs/protocol.md).
    /// They state the wanted result and never toggle, so that two clients cannot cancel each other.
    /// </summary>
    public static class Commands
    {
        public static object CreateAccident(double lon, double lat, bool allLanes) =>
            new { action = "create_accident", lon, lat, all_lanes = allLanes };

        public static object ClearAccidents() => new { action = "clear_accidents" };

        public static object SetSensorFailure(string road, bool failed) =>
            new { action = "set_sensor_failure", road, failed };

        public static object Restart(string scenario) => new { action = "restart", scenario };

        public static object SetPaused(bool paused) => new { action = "set_paused", paused };

        public static object SetSpeed(int value) => new { action = "set_speed", value };
    }
}
