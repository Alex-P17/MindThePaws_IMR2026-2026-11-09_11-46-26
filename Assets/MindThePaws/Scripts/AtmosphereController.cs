using UnityEngine;

namespace MindThePaws
{
    public enum CozyMood { Calm, Chaos, Blanket, Garden }

    /// <summary>
    /// Atmosfera jocului, adăugată automat de MindThePawsGame:
    ///  - particule ambientale în jurul jucătorului: praf de stele auriu (Calm), confetti jucăuș + bule iridescente (Chaos),
    ///    scântei calde (Pătura Moale), petale plutitoare (Grădina Amintirilor);
    ///  - sclipici la plasarea comorilor (Sparkle).
    /// UI-ul (ecuson, inventar, dialog, tranziții) e în CozyUIManager.
    /// Toate particulele merg pe timp ne-scalat, ca să continue și când Pătura Moale pune jocul pe pauză.
    /// </summary>
    public class AtmosphereController : MonoBehaviour
    {
        public Transform head;
        public bool ambientParticles = true;
        [Range(0f, 2f)] public float particleDensity = 1f;

        public CozyMood Mood { get; private set; } = CozyMood.Calm;

        ParticleSystem stardust, confetti, bubbles, embers, petals, sunMotes;
        GameObject fxRoot;

        // „golden hour” în Grădina Amintirilor: lumina se încălzește treptat, ca un apus
        [Tooltip("Secunde până când lumina caldă din Grădină ajunge la maxim.")]
        public float goldenHourSeconds = 20f;
        /// 0 = lumină normală, 1 = golden hour complet.
        public float Golden { get; private set; }
        float goldenTarget;
        GameObject goldenDome;
        Material goldenMat;
        Light[] sunLights;
        Color[] sunColors;
        float[] sunIntensities;
        Color ambientBase;
        bool lightsCaptured;

        // ------------------------------------------------------------ API

        public void SetMood(CozyMood mood)
        {
            Mood = mood;
            EnsureParticles();
            Toggle(stardust, mood == CozyMood.Calm);
            Toggle(confetti, mood == CozyMood.Chaos);
            // bulele-particule de decor erau confundate cu bulele de săpun care se sparg (alea apar la căutare): oprite
            Toggle(bubbles, false);
            Toggle(embers, mood == CozyMood.Blanket);
            Toggle(petals, mood == CozyMood.Garden);
            Toggle(sunMotes, mood == CozyMood.Garden);
            goldenTarget = mood == CozyMood.Garden ? 1f : 0f;
        }

        /// Sclipici la plasarea unei comori (sau oriunde vrei un mic "ta-da").
        public void Sparkle(Vector3 at, Color? tint = null)
        {
            var c = tint ?? new Color(1f, 0.85f, 0.4f);
            CozyFx.Burst(at + Vector3.up * 0.04f, c, 26, 0.4f, 0.022f);
            CozyFx.Burst(at + Vector3.up * 0.04f, Color.white, 10, 0.25f, 0.014f);
        }

        // ------------------------------------------------------------ loop

        void LateUpdate()
        {
            if (head == null) return;
            if (fxRoot != null) fxRoot.transform.position = head.position;
            UpdateGoldenHour(Time.unscaledDeltaTime);
        }

        // ------------------------------------------------------------ golden hour

        void UpdateGoldenHour(float dt)
        {
            if (Golden <= 0f && goldenTarget <= 0f) return;
            // intră încet (apus), dar iese repede când începe o sesiune nouă
            float speed = goldenTarget > Golden ? 1f / Mathf.Max(1f, goldenHourSeconds) : 0.6f;
            Golden = Mathf.MoveTowards(Golden, goldenTarget, dt * speed);
            float k = Mathf.SmoothStep(0f, 1f, Golden);

            EnsureGoldenDome();
            goldenDome.transform.position = head.position;
            goldenDome.SetActive(k > 0.001f);
            CozyFx.SetColor(goldenMat, new Color(1f, 1f, 1f, k));

            // luminile reale din scenă (doar la runtime, nu modificăm scena) + lumina ambientală: spre auriu-piersică
            CaptureLights();
            var warm = new Color(1f, 0.72f, 0.42f);
            for (int i = 0; i < sunLights.Length; i++)
            {
                if (sunLights[i] == null) continue;
                sunLights[i].color = Color.Lerp(sunColors[i], warm, 0.75f * k);
                sunLights[i].intensity = sunIntensities[i] * Mathf.Lerp(1f, 1.15f, k);
            }
            RenderSettings.ambientLight = Color.Lerp(ambientBase, ambientBase * 0.6f + new Color(0.55f, 0.36f, 0.22f), k);
            if (Golden <= 0f) RestoreLights();
        }

        void CaptureLights()
        {
            if (lightsCaptured) return;
            lightsCaptured = true;
            var all = FindObjectsByType<Light>(FindObjectsSortMode.None);
            var list = new System.Collections.Generic.List<Light>();
            foreach (var l in all) if (l.type == LightType.Directional) list.Add(l);
            sunLights = list.ToArray();
            sunColors = new Color[sunLights.Length];
            sunIntensities = new float[sunLights.Length];
            for (int i = 0; i < sunLights.Length; i++)
            {
                sunColors[i] = sunLights[i].color;
                sunIntensities[i] = sunLights[i].intensity;
            }
            ambientBase = RenderSettings.ambientLight;
        }

        void RestoreLights()
        {
            if (!lightsCaptured) return;
            for (int i = 0; i < sunLights.Length; i++)
            {
                if (sunLights[i] == null) continue;
                sunLights[i].color = sunColors[i];
                sunLights[i].intensity = sunIntensities[i];
            }
            RenderSettings.ambientLight = ambientBase;
            lightsCaptured = false;
        }

        /// Cupolă mare, translucidă, în jurul jucătorului: un gradient cald (piersică la orizont, auriu sus).
        /// Se desenează după obiectele opace și înaintea celor transparente: colorează camera reală (passthrough)
        /// și fundalul, dar nu și cardurile, pe Lumi sau comorile din fața ei.
        void EnsureGoldenDome()
        {
            if (goldenDome != null) return;
            goldenDome = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            goldenDome.name = "GoldenHourDome";
            var col = goldenDome.GetComponent<Collider>();
            if (col != null) Destroy(col);
            goldenDome.layer = 2;
            goldenDome.transform.localScale = Vector3.one * 16f;
            goldenMat = CozyFx.TransparentMat(Color.white);
            if (goldenMat.HasProperty("_Cull")) goldenMat.SetFloat("_Cull", 0f);
            CozyFx.SetTexture(goldenMat, GoldenGradient());
            goldenMat.renderQueue = 2999;
            var mr = goldenDome.GetComponent<MeshRenderer>();
            mr.sharedMaterial = goldenMat;
            mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            mr.receiveShadows = false;
        }

        static Texture2D GoldenGradient()
        {
            const int h = 64;
            var t = new Texture2D(1, h, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
            var g = new Gradient();
            g.SetKeys(
                new[]
                {
                    new GradientColorKey(new Color(1f, 0.62f, 0.38f), 0f),     // jos: piersică
                    new GradientColorKey(new Color(1f, 0.55f, 0.35f), 0.45f),  // orizont: portocaliu cald
                    new GradientColorKey(new Color(1f, 0.78f, 0.45f), 0.62f),  // auriu
                    new GradientColorKey(new Color(1f, 0.86f, 0.62f), 1f)      // sus: lumină caldă, palidă
                },
                new[]
                {
                    new GradientAlphaKey(0.07f, 0f),
                    new GradientAlphaKey(0.22f, 0.47f),
                    new GradientAlphaKey(0.15f, 0.62f),
                    new GradientAlphaKey(0.04f, 1f)
                });
            for (int y = 0; y < h; y++) t.SetPixel(0, y, g.Evaluate(y / (h - 1f)));
            t.Apply();
            return t;
        }

        // ------------------------------------------------------------ particule

        static void Toggle(ParticleSystem ps, bool on)
        {
            if (ps == null) return;
            if (on && !ps.isPlaying) ps.Play(true);
            else if (!on && ps.isPlaying) ps.Stop(true, ParticleSystemStopBehavior.StopEmitting);
        }

        void EnsureParticles()
        {
            if (!ambientParticles || fxRoot != null) return;
            fxRoot = new GameObject("CozyAtmosphere");
            if (head != null) fxRoot.transform.position = head.position;
            float d = Mathf.Max(0.05f, particleDensity);

            stardust = MakeSystem("Stardust", CozyFx.SoftDot, 14f * d, 6f, 9f, 0.006f, 0.016f, 0.03f,
                new Color(1f, 0.86f, 0.45f), new Color(1f, 0.95f, 0.75f), 2.2f, 0f, 0.05f);

            confetti = MakeSystem("Confetti", CozyFx.SoftDot, 22f * d, 2.5f, 4f, 0.01f, 0.022f, 0.25f,
                new Color(1f, 0.55f, 0.75f), new Color(0.55f, 0.85f, 1f), 1.8f, 0f, 0.35f);
            var cm = confetti.main;
            cm.startColor = new ParticleSystem.MinMaxGradient(RainbowGradient()) { mode = ParticleSystemGradientMode.RandomColor };

            bubbles = MakeSystem("IridescentBubbles", CozyFx.BubbleTex, 3f * d, 5f, 8f, 0.035f, 0.08f, 0.06f,
                Color.white, Color.white, 1.8f, -0.01f, 0.12f);
            var bcol = bubbles.colorOverLifetime;
            bcol.enabled = true;
            bcol.color = new ParticleSystem.MinMaxGradient(IridescentGradient());

            embers = MakeSystem("WarmEmbers", CozyFx.SoftDot, 10f * d, 5f, 8f, 0.008f, 0.02f, 0.04f,
                new Color(1f, 0.78f, 0.45f), new Color(1f, 0.9f, 0.7f), 1.6f, -0.004f, 0.05f);

            petals = MakeSystem("Petals", CozyFx.PetalTex, 9f * d, 6f, 9f, 0.02f, 0.035f, 0.05f,
                new Color(1f, 0.7f, 0.82f), new Color(1f, 0.92f, 0.95f), 2.2f, 0.012f, 0.1f);
            var pm = petals.main;
            pm.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            var rot = petals.rotationOverLifetime;
            rot.enabled = true;
            rot.z = new ParticleSystem.MinMaxCurve(-1.2f, 1.2f);
            var psh = petals.shape;
            psh.position = new Vector3(0f, 0.6f, 0f);

            // praf de soare la golden hour: puncte aurii mari și moi, care urcă încet prin lumina caldă
            sunMotes = MakeSystem("SunMotes", CozyFx.SoftDot, 16f * d, 6f, 10f, 0.01f, 0.03f, 0.03f,
                new Color(1f, 0.76f, 0.4f), new Color(1f, 0.9f, 0.68f), 2.4f, -0.006f, 0.06f);
        }

        ParticleSystem MakeSystem(string name, Texture tex, float rate, float lifeMin, float lifeMax,
            float sizeMin, float sizeMax, float speed, Color c0, Color c1, float radius, float gravity, float noise)
        {
            var go = new GameObject(name);
            go.transform.SetParent(fxRoot.transform, false);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

            var main = ps.main;
            main.loop = true;
            main.playOnAwake = false;
            main.useUnscaledTime = true;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.startLifetime = new ParticleSystem.MinMaxCurve(lifeMin, lifeMax);
            main.startSpeed = new ParticleSystem.MinMaxCurve(speed * 0.3f, speed);
            main.startSize = new ParticleSystem.MinMaxCurve(sizeMin, sizeMax);
            main.startColor = new ParticleSystem.MinMaxGradient(c0, c1);
            main.gravityModifier = gravity;
            main.maxParticles = Mathf.CeilToInt(rate * lifeMax * 1.3f) + 10;

            var em = ps.emission;
            em.rateOverTime = rate;

            var sh = ps.shape;
            sh.shapeType = ParticleSystemShapeType.Sphere;
            sh.radius = radius;
            sh.radiusThickness = 0.6f;   // nu chiar în fața ochilor

            var col = ps.colorOverLifetime;
            col.enabled = true;
            col.color = new ParticleSystem.MinMaxGradient(CozyFx.FadeGradient(Color.white, Color.white));

            var sol = ps.sizeOverLifetime;
            sol.enabled = true;
            var curve = new AnimationCurve(new Keyframe(0f, 0.6f), new Keyframe(0.5f, 1f), new Keyframe(1f, 0.7f));
            sol.size = new ParticleSystem.MinMaxCurve(1f, curve);

            if (noise > 0f)
            {
                var n = ps.noise;
                n.enabled = true;
                n.strength = noise;
                n.frequency = 0.4f;
                n.scrollSpeed = 0.2f;
                n.damping = true;
            }

            var r = go.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = CozyFx.VertexColorMat(tex);
            r.renderMode = ParticleSystemRenderMode.Billboard;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = false;
            r.minParticleSize = 0f;
            r.maxParticleSize = 0.5f;
            return ps;
        }

        static Gradient RainbowGradient()
        {
            var g = new Gradient();
            g.SetKeys(
                new[]
                {
                    new GradientColorKey(new Color(1f, 0.55f, 0.75f), 0f),
                    new GradientColorKey(new Color(1f, 0.85f, 0.4f), 0.25f),
                    new GradientColorKey(new Color(0.55f, 0.95f, 0.75f), 0.5f),
                    new GradientColorKey(new Color(0.55f, 0.8f, 1f), 0.75f),
                    new GradientColorKey(new Color(0.8f, 0.6f, 1f), 1f)
                },
                new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(1f, 1f) });
            return g;
        }

        static Gradient IridescentGradient()
        {
            var g = new Gradient();
            g.SetKeys(
                new[]
                {
                    new GradientColorKey(new Color(0.75f, 0.9f, 1f), 0f),
                    new GradientColorKey(new Color(1f, 0.75f, 0.95f), 0.35f),
                    new GradientColorKey(new Color(0.8f, 1f, 0.85f), 0.65f),
                    new GradientColorKey(new Color(1f, 0.95f, 0.7f), 1f)
                },
                new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(0.9f, 0.15f), new GradientAlphaKey(0.9f, 0.8f), new GradientAlphaKey(0f, 1f) });
            return g;
        }

        void OnDestroy()
        {
            if (fxRoot != null) Destroy(fxRoot);
            if (goldenDome != null) Destroy(goldenDome);
            RestoreLights();
        }
    }
}
