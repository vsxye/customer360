using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Threading;

namespace Customer360Launcher
{
    class Program
    {
        static int Main(string[] args)
        {
            bool checkOnly = args.Length > 0 && string.Equals(args[0], "--check-only", StringComparison.OrdinalIgnoreCase);

            Console.Title = "Customer 360 — Setup & Launcher";
            Console.WriteLine("============================================================");
            Console.WriteLine("  Customer 360 Banking Intelligence — Setup & Launcher");
            Console.WriteLine("============================================================");
            Console.WriteLine();

            string root = FindRepoRoot();
            if (root == null)
            {
                Console.WriteLine("[ERROR] Could not locate backend\\pyproject.toml and frontend\\package.json.");
                Console.WriteLine("Place Customer360Setup.exe inside the customer360 project folder and re-run.");
                PauseIfInteractive(checkOnly);
                return 1;
            }
            Console.WriteLine("Project root: " + root);
            Console.WriteLine();

            string backendDir = Path.Combine(root, "backend");
            string frontendDir = Path.Combine(root, "frontend");

            bool hasPython = HasCommand("python", "--version");
            bool hasUv = HasCommand("uv", "--version");
            bool hasNode = HasCommand("node", "--version");
            bool hasNpm = HasCommand("npm", "--version");
            bool hasDocker = HasCommand("docker", "--version");
            bool hasOllama = HasCommand("ollama", "--version");
            bool hasWinget = HasCommand("winget", "--version");

            PrintStatus("Python 3.11+", hasPython);
            PrintStatus("uv package manager", hasUv);
            PrintStatus("Node.js 18+", hasNode);
            PrintStatus("npm", hasNpm);
            PrintStatus("Docker CLI", hasDocker);
            PrintStatus("Ollama CLI", hasOllama);
            PrintStatus("winget installer", hasWinget);
            Console.WriteLine();

            if (checkOnly)
            {
                bool ollamaRunning = HttpOk("http://127.0.0.1:11434/api/tags", 4000);
                PrintStatus("Ollama service (:11434)", ollamaRunning);
                Console.WriteLine("Check-only mode completed.");
                return (hasPython && hasNode && hasNpm) ? 0 : 1;
            }

            // Offer winget installation for missing tools
            if (hasWinget && (!hasPython || !hasNode || !hasDocker || !hasOllama))
            {
                Console.Write("Some prerequisites are missing. Attempt install/update via winget? [y/N]: ");
                string ans = (Console.ReadLine() ?? "").Trim().ToLowerInvariant();
                if (ans == "y" || ans == "yes")
                {
                    if (!hasPython) RunInteractive("winget", "install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements", root);
                    if (!hasNode) RunInteractive("winget", "install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements", root);
                    if (!hasDocker) RunInteractive("winget", "install -e --id Docker.DockerDesktop --accept-source-agreements --accept-package-agreements", root);
                    if (!hasOllama) RunInteractive("winget", "install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements", root);
                    Console.WriteLine("[INFO] If new tools were installed, restart this window so PATH refreshes.");
                    hasPython = HasCommand("python", "--version");
                    hasNode = HasCommand("node", "--version");
                    hasNpm = HasCommand("npm", "--version");
                    hasDocker = HasCommand("docker", "--version");
                    hasOllama = HasCommand("ollama", "--version");
                }
            }

            // Ensure backend/.env exists from .env.example (never ships real credentials)
            string envExample = Path.Combine(root, ".env.example");
            string backendEnv = Path.Combine(backendDir, ".env");
            if (!File.Exists(backendEnv) && File.Exists(envExample))
            {
                File.Copy(envExample, backendEnv);
                Console.WriteLine("[INFO] Created backend\\.env from .env.example.");
                Console.WriteLine("       Fill in ORACLE_USER, ORACLE_PASSWORD, and ORACLE_DSN for live Oracle queries.");
            }

            // Install/update backend Python dependencies
            Console.WriteLine();
            Console.WriteLine("[1/5] Syncing Python backend dependencies...");
            if (hasUv)
            {
                RunInteractive("uv", "sync", backendDir);
            }
            else if (hasPython)
            {
                string venvPy = Path.Combine(backendDir, ".venv", "Scripts", "python.exe");
                if (!File.Exists(venvPy))
                {
                    RunInteractive("python", "-m venv .venv", backendDir);
                }
                RunInteractive(venvPy, "-m pip install --upgrade pip", backendDir);
                RunInteractive(venvPy, "-m pip install -r requirements.txt", backendDir);
            }
            else
            {
                Console.WriteLine("[ERROR] Python is required. Install Python 3.11+ and re-run.");
                PauseIfInteractive(false);
                return 1;
            }

            // Install/update frontend Node dependencies
            Console.WriteLine();
            Console.WriteLine("[2/5] Installing frontend Node dependencies...");
            if (hasNpm)
            {
                RunInteractive("cmd.exe", "/c npm install", frontendDir);
            }
            else
            {
                Console.WriteLine("[WARN] npm missing — skipping frontend install.");
            }

            // Ensure Ollama models exist if Ollama is running
            Console.WriteLine();
            Console.WriteLine("[3/5] Checking Ollama models (qwen2.5:7b, bge-m3:latest)...");
            if (hasOllama && HttpOk("http://127.0.0.1:11434/api/tags", 4000))
            {
                string tags = HttpGet("http://127.0.0.1:11434/api/tags", 4000);
                if (tags.IndexOf("qwen2.5:7b", StringComparison.OrdinalIgnoreCase) < 0)
                {
                    RunInteractive("ollama", "pull qwen2.5:7b", root);
                }
                if (tags.IndexOf("bge-m3", StringComparison.OrdinalIgnoreCase) < 0)
                {
                    RunInteractive("ollama", "pull bge-m3:latest", root);
                }
            }
            else
            {
                Console.WriteLine("[WARN] Ollama is not running on localhost:11434. Start Ollama to enable AI synthesis & embeddings.");
            }

            // Start Docker containers & run migrations + catalog seed
            Console.WriteLine();
            Console.WriteLine("[4/5] Starting Postgres (pgvector), Redis, and Keycloak via Docker Compose...");
            if (hasDocker)
            {
                int dockerExit = RunInteractive("docker", "compose up -d postgres redis keycloak", root);
                if (dockerExit == 0)
                {
                    Console.Write("Waiting for Postgres readiness");
                    for (int w = 0; w < 20; w++)
                    {
                        if (HasCommand("docker", "compose exec -T postgres pg_isready -U banking -d banking_ai", root))
                        {
                            break;
                        }
                        Console.Write(".");
                        Thread.Sleep(1000);
                    }
                    Console.WriteLine();
                    if (hasUv)
                    {
                        RunInteractive("uv", "run alembic upgrade head", backendDir);
                        RunInteractive("uv", "run python -m app.db.seed_catalog", backendDir);
                    }
                    else
                    {
                        string venvPy = Path.Combine(backendDir, ".venv", "Scripts", "python.exe");
                        RunInteractive(venvPy, "-m alembic upgrade head", backendDir);
                        RunInteractive(venvPy, "-m app.db.seed_catalog", backendDir);
                    }
                }
                else
                {
                    Console.WriteLine("[WARN] Docker engine is not running. Start Docker Desktop for pgvector/Redis/Keycloak.");
                }
            }
            else
            {
                Console.WriteLine("[WARN] Docker missing — skipping container startup.");
            }

            // Launch backend and frontend in dedicated console windows
            Console.WriteLine();
            Console.WriteLine("[5/5] Launching Customer 360 backend (:8001) and frontend (:5173)...");
            string backendCmd = hasUv
                ? "title Customer 360 Backend (:8001) && uv run python -m app.main"
                : "title Customer 360 Backend (:8001) && .venv\\Scripts\\python.exe -m app.main";
            StartWindow(backendCmd, backendDir);

            if (hasNpm)
            {
                StartWindow("title Customer 360 Frontend (:5173) && npm run dev", frontendDir);
            }

            // Poll backend health and open browser
            Console.Write("Waiting for API health check");
            bool healthy = false;
            for (int i = 0; i < 20; i++)
            {
                if (HttpOk("http://127.0.0.1:8001/api/health", 2000))
                {
                    healthy = true;
                    break;
                }
                Console.Write(".");
                Thread.Sleep(1000);
            }
            Console.WriteLine();
            Console.WriteLine(healthy ? "[OK] Backend API is live on http://127.0.0.1:8001" : "[INFO] Backend is still starting; check the Backend window.");

            try
            {
                Process.Start(new ProcessStartInfo("http://localhost:5173") { UseShellExecute = true });
            }
            catch (Exception) { }

            Console.WriteLine();
            Console.WriteLine("Customer 360 launched! Open http://localhost:5173 in your browser.");
            Console.WriteLine("Close the Backend and Frontend terminal windows when you finish.");
            PauseIfInteractive(false);
            return 0;
        }

        static string FindRepoRoot()
        {
            string[] candidates = new string[]
            {
                AppDomain.CurrentDomain.BaseDirectory,
                Environment.CurrentDirectory,
                Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "..")),
            };
            foreach (string c in candidates)
            {
                if (File.Exists(Path.Combine(c, "backend", "pyproject.toml")) &&
                    File.Exists(Path.Combine(c, "frontend", "package.json")))
                {
                    return c.TrimEnd(Path.DirectorySeparatorChar);
                }
            }
            return null;
        }

        static void PrintStatus(string label, bool ok)
        {
            Console.WriteLine(string.Format("  [{0}] {1}", ok ? "OK" : "MISSING", label));
        }

        static bool HasCommand(string file, string args, string cwd = null)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/c " + file + " " + args + " >nul 2>&1")
                {
                    UseShellExecute = false,
                    CreateNoWindow = true,
                };
                if (!string.IsNullOrEmpty(cwd)) psi.WorkingDirectory = cwd;
                using (Process p = Process.Start(psi))
                {
                    if (p == null) return false;
                    p.WaitForExit(5000);
                    return p.ExitCode == 0;
                }
            }
            catch { return false; }
        }

        static int RunInteractive(string file, string args, string cwd)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo(file, args)
                {
                    WorkingDirectory = cwd,
                    UseShellExecute = false,
                };
                using (Process p = Process.Start(psi))
                {
                    if (p == null) return -1;
                    p.WaitForExit();
                    return p.ExitCode;
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine("[WARN] Failed to run " + file + ": " + ex.Message);
                return -1;
            }
        }

        static void StartWindow(string cmd, string cwd)
        {
            ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/k " + cmd)
            {
                WorkingDirectory = cwd,
                UseShellExecute = true,
            };
            Process.Start(psi);
        }

        static bool HttpOk(string url, int timeoutMs)
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
                req.Timeout = timeoutMs;
                req.Method = "GET";
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                {
                    return (int)resp.StatusCode >= 200 && (int)resp.StatusCode < 300;
                }
            }
            catch { return false; }
        }

        static string HttpGet(string url, int timeoutMs)
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
                req.Timeout = timeoutMs;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (StreamReader reader = new StreamReader(resp.GetResponseStream()))
                {
                    return reader.ReadToEnd();
                }
            }
            catch { return ""; }
        }

        static void PauseIfInteractive(bool skip)
        {
            if (skip) return;
            Console.WriteLine();
            Console.Write("Press Enter to exit...");
            Console.ReadLine();
        }
    }
}
