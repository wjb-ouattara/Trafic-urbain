using System;
using System.IO;
using System.Net.Http;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;

namespace Traffic
{
    /// <summary>
    /// Reads the map then the frames in the background, and reconnects forever.
    /// Unity objects must only be touched on the main thread, so results are left here for TrafficScene to pick up.
    /// </summary>
    public sealed class TrafficConnection : IDisposable
    {
        const int RetryDelayMs = 2000;

        readonly string address;
        readonly HttpClient http = new HttpClient { Timeout = TimeSpan.FromSeconds(10) };
        readonly CancellationTokenSource stop = new CancellationTokenSource();
        string lastMapText;
        CityMap newMap;
        TrafficFrame newFrame;
        volatile bool connected;
        volatile string error;

        public bool Connected => connected;
        /// <summary>Why the last attempt failed, or null.</summary>
        public string Error => error;

        public TrafficConnection(string address)
        {
            this.address = address;
        }

        public void Start() => _ = Task.Run(RunAsync);

        /// <summary>The map, once per change of city.</summary>
        public CityMap TakeMap() => Interlocked.Exchange(ref newMap, null);

        /// <summary>The latest frame. Older frames that were not displayed in time are skipped.</summary>
        public TrafficFrame TakeFrame() => Interlocked.Exchange(ref newFrame, null);

        async Task RunAsync()
        {
            while (!stop.IsCancellationRequested)
            {
                try
                {
                    await LoadMapAsync();
                    await ReceiveFramesAsync();
                    error = "connection closed by the server";
                }
                catch (Exception e)
                {
                    error = e.GetBaseException().Message;
                }
                connected = false;
                try { await Task.Delay(RetryDelayMs, stop.Token); }
                catch (OperationCanceledException) { }
            }
            http.Dispose();
        }

        async Task LoadMapAsync()
        {
            using HttpResponseMessage response = await http.GetAsync($"http://{address}/api/map", stop.Token);
            response.EnsureSuccessStatusCode();
            string text = await response.Content.ReadAsStringAsync();
            if (text == lastMapText) return;            // same city as before the disconnection
            var map = JsonConvert.DeserializeObject<CityMap>(text);
            if (map == null || map.Roads.Length == 0) throw new InvalidDataException("the server sent an empty map");
            Interlocked.Exchange(ref newFrame, null);   // it belonged to the previous city
            Interlocked.Exchange(ref newMap, map);
            lastMapText = text;
        }

        async Task ReceiveFramesAsync()
        {
            using var socket = new ClientWebSocket();
            await socket.ConnectAsync(new Uri($"ws://{address}/ws?client=unity"), stop.Token);
            connected = true;
            error = null;
            var buffer = new ArraySegment<byte>(new byte[64 * 1024]);
            using var message = new MemoryStream();
            while (true)
            {
                message.SetLength(0);
                WebSocketReceiveResult part;
                do
                {
                    part = await socket.ReceiveAsync(buffer, stop.Token);
                    if (part.MessageType == WebSocketMessageType.Close) return;
                    message.Write(buffer.Array, 0, part.Count);
                } while (!part.EndOfMessage);
                string text = Encoding.UTF8.GetString(message.GetBuffer(), 0, (int)message.Length);
                var frame = JsonConvert.DeserializeObject<TrafficFrame>(text);
                if (frame != null && frame.Type == "frame") Interlocked.Exchange(ref newFrame, frame);
            }
        }

        public void Dispose() => stop.Cancel();
    }
}
