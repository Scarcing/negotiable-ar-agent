using System;
using System.IO;
using System.Text;

namespace NegotiableAR
{
    public static class VoiceWav
    {
        public static byte[] Encode(float[] interleaved, int channels, int sourceRate)
        {
            if (channels < 1 || sourceRate < 8000 || interleaved == null || interleaved.Length < channels) throw new ArgumentException("Invalid microphone audio");
            int inputFrames = interleaved.Length / channels;
            int outputFrames = Math.Max(1, (int)((long)inputFrames * 16000 / sourceRate));
            using (var stream = new MemoryStream())
            using (var writer = new BinaryWriter(stream, Encoding.ASCII, true))
            {
                writer.Write(Encoding.ASCII.GetBytes("RIFF")); writer.Write(36 + outputFrames * 2);
                writer.Write(Encoding.ASCII.GetBytes("WAVEfmt ")); writer.Write(16); writer.Write((short)1); writer.Write((short)1);
                writer.Write(16000); writer.Write(32000); writer.Write((short)2); writer.Write((short)16);
                writer.Write(Encoding.ASCII.GetBytes("data")); writer.Write(outputFrames * 2);
                for (int i = 0; i < outputFrames; i++)
                {
                    double position = (double)i * sourceRate / 16000;
                    int lo = Math.Min((int)position, inputFrames - 1), hi = Math.Min(lo + 1, inputFrames - 1);
                    double fraction = position - lo, sample = 0;
                    for (int channel = 0; channel < channels; channel++) sample += interleaved[lo * channels + channel] * (1 - fraction) + interleaved[hi * channels + channel] * fraction;
                    sample = Math.Max(-1, Math.Min(1, sample / channels));
                    writer.Write((short)Math.Round(sample * 32767));
                }
                writer.Flush(); return stream.ToArray();
            }
        }
    }
}
