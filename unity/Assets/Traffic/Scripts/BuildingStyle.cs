namespace Traffic
{
    public enum BalconyKind { None, ParapetAndRail, Bars, Parapet }

    /// <summary>What makes two buildings of the same street look different. The numbers are places in the lists of TrafficMaterials.</summary>
    public class BuildingStyle
    {
        public const int Walls = 5, Accents = 4, ShutterColours = 4, Roofs = 2;

        public int Wall, Accent, Shutters, Roof;
        public BalconyKind Balconies = BalconyKind.ParapetAndRail;
        public float BayWidth = 3.5f, WindowWidth = 1.9f;       // metres
        public bool Shops = true, Lintels, LongBalconies = true, LargeSign;

        /// <summary>The corner building of the junction.</summary>
        public static BuildingStyle Corner => new BuildingStyle { LargeSign = true };

        /// <summary>Always the same style for the same number and height.</summary>
        public static BuildingStyle Draw(int number, float height)
        {
            var random = new System.Random(number * 7919 + 17);
            var style = new BuildingStyle
            {
                Wall = number % Walls,                          // two neighbours of the list never have the same wall
                Accent = random.Next(Accents),
                Shutters = random.Next(ShutterColours),
                Roof = random.Next(Roofs),
                Balconies = (BalconyKind)(1 + random.Next(3)),
                BayWidth = 3.1f + 0.9f * (float)random.NextDouble(),
                WindowWidth = 1.2f + 0.8f * (float)random.NextDouble(),
                Shops = random.NextDouble() < 0.7,
                Lintels = random.NextDouble() < 0.5,
                LongBalconies = random.NextDouble() < 0.4,
            };
            if (height < 40) return style;
            // a tower of offices: wide windows and no balcony
            style.Balconies = BalconyKind.None;
            style.WindowWidth = 2.7f;
            style.BayWidth = 3.4f;
            style.Shops = true;
            return style;
        }
    }
}
