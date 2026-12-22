using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;

namespace Customer360Launcher
{
    internal static class Program
    {
        private static int Main(string[] args)
        {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string script = Path.Combine(root, "setup_and_run.ps1");
            if (!File.Exists(script))
            {
                root = Environment.CurrentDirectory;
                script = Path.Combine(root, "setup_and_run.ps1");
            }
            if (!File.Exists(script))
            {
                Console.Error.WriteLine("Place Customer360Setup.exe in the Customer 360 project folder.");
                return 1;
            }

            var switches = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            {
                { "--check-only", "-CheckOnly" },
                { "--local", "-Local" },
                { "--skip-prompt", "-SkipPrompt" },
                { "--update", "-Update" },
                { "--no-browser", "-NoBrowser" },
                { "--docker-ollama", "-DockerOllama" },
            };
            var arguments = new List<string>
            {
                "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "\"" + script + "\"",
            };
            foreach (string argument in args)
            {
                string setupSwitch;
                if (!switches.TryGetValue(argument, out setupSwitch))
                {
                    Console.Error.WriteLine("Unknown setup option. Use --check-only, --local, --skip-prompt, --update, --no-browser, or --docker-ollama.");
                    return 1;
                }
                arguments.Add(setupSwitch);
            }

            var startInfo = new ProcessStartInfo
            {
                FileName = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                Arguments = string.Join(" ", arguments),
                WorkingDirectory = root,
                UseShellExecute = false,
            };
            try
            {
                using (var setup = Process.Start(startInfo))
                {
                    setup.WaitForExit();
                    return setup.ExitCode;
                }
            }
            catch (Exception exception)
            {
                Console.Error.WriteLine("Customer 360 setup could not start. " + exception.Message);
                return 1;
            }
        }
    }
}
