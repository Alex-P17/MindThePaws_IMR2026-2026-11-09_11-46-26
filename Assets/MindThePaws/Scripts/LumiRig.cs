using System.Collections.Generic;
using UnityEngine;

namespace MindThePaws
{
    /// <summary>
    /// Animația modelului „fairy_lumi” (din Blender), toată lină, pe sinusuri ușoare:
    ///  - Lumi respiră calm (pieptul/corpul se umflă puțin) și se legănă ușor din glezne;
    ///  - aripile (Lumi_Wing_L / _R) bat moale, cu o mică pauză („plutire”) între bătăi;
    ///  - norul se leagănă foarte puțin; stelele (Star_01..N) se rotesc pe inelul înclinat și sclipesc.
    /// Pivotul orbitei (Lumi_StarOrbit) se creează aici, în centrul inelului. Se adaugă singur din Graybox.FairyLumi.
    /// </summary>
    public class LumiRig : MonoBehaviour
    {
        public float flapHz = 1.1f, flapDegrees = 13f;
        public float breathHz = 0.28f, breathAmount = 0.014f, swayDegrees = 1.6f;
        public float orbitDegPerSec = 12f;
        public Vector3 orbitTilt = new Vector3(9f, 0f, -4f);

        Transform fairy, cloud, wingL, wingR, orbit;
        Quaternion wingL0, wingR0, fairyR0, cloudR0;
        Vector3 fairyS0, cloudP0;
        readonly List<Transform> stars = new List<Transform>();
        readonly List<Vector3> starScale0 = new List<Vector3>();
        float t0;

        public static LumiRig Attach(GameObject go)
        {
            if (go == null) return null;
            var r = go.GetComponent<LumiRig>();
            return r != null ? r : go.AddComponent<LumiRig>();
        }

        static Transform FindDeep(Transform root, string name)
        {
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
                if (t.name == name) return t;
            return null;
        }

        void Start()
        {
            t0 = Random.value * 10f;
            if (sprite == null)
            {
                fairy = FindDeep(transform, "Lumi_Fairy");
                wingL = FindDeep(transform, "Lumi_Wing_L");
                wingR = FindDeep(transform, "Lumi_Wing_R");
            }
            cloud = FindDeep(transform, "Lumi_Cloud");
            if (fairy != null) { fairyR0 = fairy.localRotation; fairyS0 = fairy.localScale; }
            if (cloud != null) { cloudR0 = cloud.localRotation; cloudP0 = cloud.localPosition; }
            if (wingL != null) wingL0 = wingL.localRotation;
            if (wingR != null) wingR0 = wingR.localRotation;
            // aripile se mișcă împreună cu corpul (legănat / respirație): le punem sub Lumi_Fairy
            if (fairy != null)
            {
                if (wingL != null) wingL.SetParent(fairy, true);
                if (wingR != null) wingR.SetParent(fairy, true);
                if (wingL != null) wingL0 = wingL.localRotation;
                if (wingR != null) wingR0 = wingR.localRotation;
            }

            var ring = FindDeep(transform, "Lumi_OrbitalRing");
            if (ring == null) return;
            var parent = ring.parent;
            var rr = ring.GetComponent<Renderer>();
            Vector3 center = rr != null ? rr.bounds.center : ring.position;
            orbit = new GameObject("Lumi_StarOrbit").transform;
            orbit.SetParent(parent, false);
            orbit.position = center;
            orbit.localRotation = Quaternion.identity;
            orbit.localScale = Vector3.one;
            ring.SetParent(orbit, true);
            foreach (var t in parent.GetComponentsInChildren<Transform>(true))
                if (t.name.StartsWith("Star_") && t.parent == parent) stars.Add(t);
            foreach (var s in stars)
            {
                s.SetParent(orbit, true);
                starScale0.Add(s.localScale);
            }
            orbit.localRotation = Quaternion.Euler(orbitTilt);
        }

        void Update()
        {
            float t = Time.time + t0;
            // respirația și legănatul (pivotul lui Lumi e la tălpi, pe nor)
            if (fairy != null)
            {
                float br = Mathf.Sin(t * Mathf.PI * 2f * breathHz);
                fairy.localScale = new Vector3(fairyS0.x * (1f + breathAmount * 0.5f * br),
                                               fairyS0.y * (1f + breathAmount * br),
                                               fairyS0.z * (1f + breathAmount * 0.5f * br));
                fairy.localRotation = fairyR0 * Quaternion.Euler(0f, 0f, Mathf.Sin(t * 0.7f) * swayDegrees)
                                              * Quaternion.Euler(Mathf.Sin(t * 0.53f + 1f) * swayDegrees * 0.5f, 0f, 0f);
            }
            if (cloud != null)
            {
                cloud.localRotation = cloudR0 * Quaternion.Euler(Mathf.Sin(t * 0.45f) * 1.2f, 0f, Mathf.Sin(t * 0.38f + 2f) * 1.2f);
                cloud.localPosition = cloudP0 + new Vector3(0f, Mathf.Sin(t * 0.9f) * 0.0006f, 0f);
            }
            // aripile: bătaie moale (curbă netezită), cu o scurtă plutire între bătăi
            float ph = Mathf.Repeat(t * flapHz, 1f);
            float flap = Mathf.Sin(ph * Mathf.PI * 2f);
            flap = Mathf.Sign(flap) * Mathf.Pow(Mathf.Abs(flap), 0.8f) * flapDegrees;
            if (wingL != null) wingL.localRotation = wingL0 * Quaternion.AngleAxis(-flap, Vector3.up);
            if (wingR != null) wingR.localRotation = wingR0 * Quaternion.AngleAxis(flap, Vector3.up);
            if (orbit != null)
                orbit.localRotation = Quaternion.Euler(orbitTilt) * Quaternion.Euler(0f, t * orbitDegPerSec, 0f);
            for (int i = 0; i < stars.Count; i++)
            {
                if (stars[i] == null) continue;
                float k = 1f + 0.12f * Mathf.Sin(t * 2.1f + i * 1.7f);
                stars[i].localScale = starScale0[i] * k;
            }
        }

        // ------------------------------------------------------------ Lumi 2D (din desenul de referință)

        Transform sprite;
        Vector3 spriteS0, spriteP0;

        /// Dacă există „fairy_lumi_sprite.png” lângă model, Lumi apare ca în desen: un „sticker” 2D (quad nelluminat,
        /// mereu cu fața spre jucător) care stă pe norul 3D, în locul corpului 3D. Norul, inelul și stelele rămân 3D.
        public bool ApplySprite()
        {
            var tex = Resources.Load<Texture2D>(AutoAssetLoader.ModelsPath + "fairy_lumi_sprite");
            var body = FindDeep(transform, "Lumi_Fairy");
            if (tex == null || body == null) return false;
            var parent = body.parent;
            // înălțimea lui Lumi 3D (corp + aripi + păr) → aceeași mărime pentru desen; picioarele pe nor
            Bounds b = new Bounds(); bool has = false;
            foreach (var n in new[] { "Lumi_Fairy", "Lumi_Wing_L", "Lumi_Wing_R" })
            {
                var t = FindDeep(transform, n);
                if (t == null) continue;
                foreach (var r in t.GetComponentsInChildren<Renderer>(true))
                {
                    if (!has) { b = r.bounds; has = true; } else b.Encapsulate(r.bounds);
                    r.enabled = false;                                   // ascundem Lumi 3D
                }
            }
            if (!has) return false;
            float hWorld = b.size.y * 1.2f;                               // puțin mai mare decât corpul 3D: e vedeta
            float scale = parent != null ? parent.lossyScale.y : 1f;
            float hLocal = hWorld / Mathf.Max(1e-5f, scale);
            float wLocal = hLocal * tex.width / Mathf.Max(1, tex.height);

            var go = new GameObject("Lumi_Sprite");
            go.transform.SetParent(parent, false);
            go.transform.position = new Vector3(b.center.x, b.min.y, b.center.z);
            var mesh = new Mesh { name = "LumiSpriteQuad" };
            mesh.vertices = new[] { new Vector3(-wLocal / 2, 0, 0), new Vector3(wLocal / 2, 0, 0),
                                    new Vector3(-wLocal / 2, hLocal, 0), new Vector3(wLocal / 2, hLocal, 0) };
            mesh.uv = new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) };
            mesh.triangles = new[] { 0, 2, 1, 2, 3, 1 };
            mesh.RecalculateNormals(); mesh.RecalculateBounds();
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = go.AddComponent<MeshRenderer>();
            var shader = Shader.Find("Universal Render Pipeline/Unlit");
            var m = new Material(shader != null ? shader : Shader.Find("Unlit/Transparent"));
            if (m.HasProperty("_BaseMap")) m.SetTexture("_BaseMap", tex);
            if (m.HasProperty("_MainTex")) m.SetTexture("_MainTex", tex);
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", Color.white);
            CozyFx.MakeTransparent(m);
            if (m.HasProperty("_Cull")) m.SetFloat("_Cull", 0f);
            mr.sharedMaterial = m;
            mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            sprite = go.transform;
            spriteS0 = sprite.localScale;
            spriteP0 = sprite.localPosition;
            fairy = null; wingL = null; wingR = null;                    // animăm desenul, nu corpul 3D ascuns
            FaceCamera();
            return true;
        }

        void FaceCamera()
        {
            if (sprite == null) return;
            var cam = Camera.main;
            if (cam == null) return;
            var d = sprite.position - cam.transform.position;
            d.y = 0f;
            if (d.sqrMagnitude > 1e-6f) sprite.rotation = Quaternion.LookRotation(d.normalized, Vector3.up);
        }

        void LateUpdate()
        {
            if (sprite == null) return;
            float t = Time.time + t0;
            float br = Mathf.Sin(t * Mathf.PI * 2f * breathHz);
            sprite.localScale = new Vector3(spriteS0.x * (1f - 0.006f * br), spriteS0.y * (1f + breathAmount * br), spriteS0.z);
            sprite.localPosition = spriteP0 + new Vector3(0f, (0.5f + 0.5f * Mathf.Sin(t * 1.3f)) * 0.004f, 0f);
            FaceCamera();
            sprite.rotation *= Quaternion.Euler(0f, 0f, Mathf.Sin(t * 0.7f) * swayDegrees);
        }

        static void SetEmission(Material m, Color c)
        {
            if (!m.HasProperty("_EmissionColor")) return;
            m.EnableKeyword("_EMISSION");
            m.SetColor("_EmissionColor", c);
            m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
        }

        /// Materialele speciale:
        ///  - aripile: roz-corai translucid, dar destul de opac ca să rămână roz pe orice fundal (și din spate),
        ///    cu o ușoară lumină proprie (fețele din spate nu se mai înnegresc), vizibile pe ambele fețe;
        ///  - norul: puțin mai cald/mai stins, ca să nu se „ardă” în lumina scenei;
        ///  - inelul: translucid, cu strălucire moale; stelele: galben cald, strălucitoare.
        public static void StyleMaterials(GameObject go)
        {
            if (go == null) return;
            foreach (var r in go.GetComponentsInChildren<Renderer>(true))
            {
                string n = r.gameObject.name;
                bool wing = n.StartsWith("Lumi_Wing"), ring = n == "Lumi_OrbitalRing", star = n.StartsWith("Star_");
                bool cloud = n == "Lumi_Cloud";
                foreach (var m in r.materials)
                {
                    if (m == null) continue;
                    if (wing)
                    {
                        CozyFx.MakeTransparent(m);
                        if (m.HasProperty("_Cull")) m.SetFloat("_Cull", 0f);
                        if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", new Color(1f, 0.93f, 0.93f, 0.82f));
                        if (m.HasProperty("_Smoothness")) m.SetFloat("_Smoothness", 0.7f);
                        SetEmission(m, new Color(0.32f, 0.15f, 0.15f));
                    }
                    else if (ring)
                    {
                        CozyFx.MakeTransparent(m);
                        if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", new Color(1f, 0.95f, 0.85f, 0.55f));
                        SetEmission(m, new Color(1f, 0.9f, 0.7f) * 0.45f);
                    }
                    else if (star)
                    {
                        if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", new Color(1f, 0.88f, 0.55f));
                        SetEmission(m, new Color(1f, 0.8f, 0.42f) * 0.6f);
                    }
                    else if (cloud)
                    {
                        if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", new Color(0.9f, 0.87f, 0.85f));
                        if (m.HasProperty("_Smoothness")) m.SetFloat("_Smoothness", 0.35f);
                    }
                }
            }
        }
    }
}
