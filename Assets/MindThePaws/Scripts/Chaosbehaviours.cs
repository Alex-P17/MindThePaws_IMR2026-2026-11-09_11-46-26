using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace MindThePaws
{
    public class ChaosBehaviours : MonoBehaviour
    {
        public float lookAngle = 15f;
        public int bubbleCount = 10;
        public float zoomieSpeed = 1.1f;
        [Tooltip("Raza cercului pe care aleargă Mochi în jurul tău (m). Înainte 0.6 m: era aproape mereu sub / în spatele tău.")]
        public float zoomieRadius = 1.2f;
        public int distractionLookCount;
        public float distractionLookSeconds;

        class GazeTarget
        {
            public Transform t;
            public float lift;
            public bool looking;
        }

        public static readonly string[] PuppyNames = { "Mochi", "Gogoașă", "Fasolică" };
        public static readonly string[] PuppyRoles = { "Zoomie", "Hoțomanul", "Lipicioasa" };
        public static readonly string[] PuppyKeys = { "corgi_mochi", "corgi_gogoasa", "corgi_fasolica" };
        public static readonly Color[] CollarColors =
        {
            new Color(0.45f, 0.68f, 1f),   // Mochi: zgardă albastră
            new Color(1f, 0.55f, 0.75f),   // Gogoașă: zgardă roz
            new Color(0.45f, 0.82f, 0.55f) // Fasolică: zgardă verde
        };

        [Tooltip("Biscuit „Lătrătorul” (al 4-lea cățel, doar în faza de căutare).")]
        public bool includeBarker = true;

        Transform head;
        float floorY;
        List<Vector3> positions = new List<Vector3>();
        List<string> types = new List<string>();
        float intensity = 1f;
        bool running;
        bool frozen;
        int puppyStage;          // câți dintre cei 3 căței sunt în scenă
        bool extrasOn;           // pisica, bulele, mirajele, lătrătorul
        readonly bool[] petted = new bool[3];
        readonly GameObject[] puppyObjs = new GameObject[3];
        readonly CozyLabel[] tags = new CozyLabel[3];
        readonly List<GameObject> spawned = new List<GameObject>();
        readonly List<GameObject> puppies = new List<GameObject>();

        // bule de săpun spargibile („Pop!”) din faza de căutare
        sealed class PopBubble
        {
            public GameObject go;
            public float radius;
            public bool mirage;
            public float respawnAt = -1f;
        }
        readonly List<PopBubble> bubbles = new List<PopBubble>();
        public int PopCount { get; private set; }
        /// De câte ori a aruncat jucătorul mingea lui Biscuit (distragere „plăcută”).
        public int BallThrows { get; private set; }
        /// Biscuit tocmai a lăsat mingea în fața jucătorului (true = prima dată în sesiune), ca jocul să-l anunțe prin Lumi.
        public System.Action<bool> OnBallOffered;
        bool ballOfferedOnce;
        BarkerRunner barkerRun;
        [Tooltip("După câte secunde reapare o bulă spartă.")]
        public float bubbleRespawnSeconds = 5f;
        readonly List<GazeTarget> gaze = new List<GazeTarget>();

        public bool Running => running;
        public bool Frozen => frozen;

        /// Pornește Ziua cu Zoomies. Cățeii apar apoi pe rând cu SpawnPuppy(0..2), iar restul haosului cu SpawnGuessExtras().
        public void Begin(Transform headTransform, float floor, List<Vector3> treasurePositions, List<string> treasureTypes, float chaosIntensity)
        {
            Clear();
            head = headTransform;
            floorY = floor;
            positions = new List<Vector3>(treasurePositions);
            types = new List<string>(treasureTypes);
            intensity = Mathf.Clamp(chaosIntensity, 0.25f, 1f);
            running = true;
            frozen = false;
            puppyStage = 0;
            extrasOn = false;
            barkerRun = null;
            for (int i = 0; i < 3; i++) petted[i] = false;
        }

        /// Toți cei 3 căței + pisica + bulele (folosit dacă vrei haosul complet dintr-o dată).
        public void BeginAll(Transform headTransform, float floor, List<Vector3> treasurePositions, List<string> treasureTypes, float chaosIntensity)
        {
            Begin(headTransform, floor, treasurePositions, treasureTypes, chaosIntensity);
            for (int i = 0; i < 3; i++) SpawnPuppy(i);
            SpawnGuessExtras();
        }

        public Transform Puppy(int i)
        {
            return i >= 0 && i < 3 && puppyObjs[i] != null ? puppyObjs[i].transform : null;
        }

        public void MarkPetted(int i)
        {
            if (i < 0 || i >= 3) return;
            petted[i] = true;
            if (tags[i] != null)
            {
                tags[i].text = PuppyNames[i] + " <size=40>· mângâiat</size>";
                tags[i].SetPanelColors(new Color(1f, 0.97f, 0.92f, 0.92f), CollarColors[i]);
            }
        }

        /// Puncte de „prindere” pe corpul cățelului (spate, cap, crupă) pentru raza mâinii / mouse-ului.
        public static Vector3[] BodyPoints(Transform t)
        {
            return new[]
            {
                t.TransformPoint(new Vector3(0f, 0.13f, 0f)),
                t.TransformPoint(new Vector3(0f, 0.2f, 0.2f)),
                t.TransformPoint(new Vector3(0f, 0.12f, -0.13f))
            };
        }

        /// Cățelul e fericit: val de inimioare, lătrat vesel, tors și dat din codiță.
        public static void Celebrate(Transform t, float pitch = 1.3f)
        {
            if (t == null) return;
            CozyFx.Hearts(t.position + Vector3.up * 0.28f, 14, 0.045f);
            AudioDirector.Sfx("bark", t.position + Vector3.up * 0.2f, 0.7f, pitch);
            AudioDirector.Sfx("purr", t.position, 0.6f);
            var w = t.GetComponent<HappyWag>();
            if (w == null) w = t.gameObject.AddComponent<HappyWag>();
            w.Play();
        }

        public void Celebrate(int i)
        {
            Celebrate(Puppy(i), 1.25f + 0.08f * i);
        }

        public void Highlight(int i, bool on)
        {
            if (i < 0 || i >= 3 || tags[i] == null) return;
            var c = CollarColors[i];
            tags[i].SetPanelColors(on ? Color.Lerp(Color.white, c, 0.35f) : new Color(1f, 1f, 1f, 0.88f), on ? CozyUI.Gold : c);
        }

        public Transform SpawnPuppy(int i)
        {
            if (!running || head == null || i < 0 || i >= 3) return null;
            if (puppyObjs[i] != null) return puppyObjs[i].transform;
            var center = new Vector3(head.position.x, floorY, head.position.z);
            GameObject go;
            switch (i)
            {
                case 0:
                {
                    // Mochi „Zoomie”: cercuri rapide în jurul picioarelor
                    go = Graybox.Corgi("Mochi_Zoomie", PuppyKeys[0]);
                    go.transform.position = center + new Vector3(zoomieRadius, 0f, 0f);
                    var zr = go.AddComponent<ZoomieRunner>();
                    zr.head = head;
                    zr.floorY = floorY;
                    zr.radius = zoomieRadius;
                    zr.speed = zoomieSpeed * Mathf.Lerp(0.7f, 1f, intensity);
                    break;
                }
                case 1:
                {
                    // Gogoașă „Hoțomanul”: fuge prin cameră cu o momeală (clonă a unei comori) în bot
                    go = Graybox.Corgi("Gogoasa_Thief", PuppyKeys[1]);
                    if (types.Count > 0)
                    {
                        var decoy = Graybox.TreasureByType(types[Random.Range(0, types.Count)], false, true);
                        if (MouthPoint(go, out Vector3 mouth, out Transform headBone))
                        {
                            // ținută de-a curmezișul, în bot, prinsă de osul capului (se mișcă odată cu capul)
                            decoy.transform.SetPositionAndRotation(mouth, go.transform.rotation * Quaternion.Euler(0f, 90f, 0f));
                            decoy.transform.localScale = Vector3.one * 0.5f;
                            decoy.transform.SetParent(headBone, true);
                        }
                        else
                        {
                            decoy.transform.SetParent(go.transform, false);
                            decoy.transform.localPosition = new Vector3(0f, 0.2f, 0.27f);
                            decoy.transform.localScale = Vector3.one * 0.55f;
                        }
                    }
                    var f = head.forward; f.y = 0f;
                    if (f.sqrMagnitude < 0.01f) f = Vector3.forward;
                    go.transform.position = center + Quaternion.Euler(0f, 70f, 0f) * f.normalized * 1.3f;
                    var tw = go.AddComponent<CorgiWander>();
                    tw.center = center;
                    tw.floorY = floorY;
                    tw.radius = 1.7f;
                    tw.speed = 0.8f * Mathf.Lerp(0.7f, 1f, intensity);
                    break;
                }
                default:
                {
                    // Fasolică „Lipicioasa”: stă lângă o ascunzătoare și dă din cap
                    go = Graybox.Corgi("Fasolica_Clingy", PuppyKeys[2]);
                    var p = positions.Count > 0 ? positions[Random.Range(0, positions.Count)] : center + Vector3.forward;
                    var toHead = head.position - p;
                    toHead.y = 0f;
                    var off = toHead.sqrMagnitude > 1e-4f ? toHead.normalized * 0.16f : Vector3.zero;
                    go.transform.position = new Vector3(p.x + off.x, floorY, p.z + off.z);
                    var cn = go.AddComponent<ClingyNod>();
                    cn.head = head;
                    break;
                }
            }
            puppyObjs[i] = go;
            Track(go, 0.15f, true);
            tags[i] = NameTag(go.transform, i);
            if (petted[i]) MarkPetted(i);
            puppyStage = Mathf.Max(puppyStage, i + 1);
            CozyFx.Burst(go.transform.position + Vector3.up * 0.15f, CollarColors[i], 16, 0.35f, 0.02f);
            AudioDirector.Sfx("bark", go.transform.position + Vector3.up * 0.2f, 0.55f, 1.15f + 0.08f * i);
            return go.transform;
        }

        /// Gura unui cățel-model: vârful botului (cel mai din față vertex al capului), puțin mai jos; plus osul capului.
        public static bool MouthPoint(GameObject go, out Vector3 world, out Transform headBone)
        {
            world = default;
            headBone = null;
            var smr = go.GetComponentInChildren<SkinnedMeshRenderer>();
            if (smr == null || smr.sharedMesh == null) return false;
            var bones = smr.bones;
            int hi = -1;
            for (int b = 0; b < bones.Length; b++)
                if (bones[b] != null && string.Equals(bones[b].name, "head", System.StringComparison.OrdinalIgnoreCase)) { hi = b; break; }
            if (hi < 0)
                for (int b = 0; b < bones.Length; b++)
                    if (bones[b] != null && bones[b].name.ToLowerInvariant().Contains("head")) { hi = b; break; }
            var baked = new Mesh();
            smr.BakeMesh(baked, true);
            var vs = baked.vertices;
            var bw = smr.sharedMesh.boneWeights;
            var tr = smr.transform;
            float minY = float.MaxValue, maxY = float.MinValue;
            var loc = new Vector3[vs.Length];
            for (int v = 0; v < vs.Length; v++)
            {
                loc[v] = go.transform.InverseTransformPoint(tr.position + tr.rotation * vs[v]);
                minY = Mathf.Min(minY, loc[v].y);
                maxY = Mathf.Max(maxY, loc[v].y);
            }
            Object.Destroy(baked);
            float h = maxY - minY;
            int best = -1;
            for (int v = 0; v < loc.Length; v++)
            {
                bool isHead = hi >= 0 && bw.Length == loc.Length
                    ? (bw[v].boneIndex0 == hi && bw[v].weight0 > 0.5f)
                    : loc[v].y > minY + h * 0.55f;
                if (!isHead || Mathf.Abs(loc[v].x) > h * 0.12f) continue;
                if (best < 0 || loc[v].z > loc[best].z) best = v;
            }
            // nasul (materialul „Nose”) e reperul cel mai sigur: gura e chiar sub el (ochii ies uneori mai în față decât botul)
            var mats = smr.sharedMaterials;
            var shared = smr.sharedMesh;
            for (int sm = 0; sm < shared.subMeshCount && sm < mats.Length; sm++)
            {
                if (mats[sm] == null || !mats[sm].name.ToLowerInvariant().Contains("nose")) continue;
                var tris = shared.GetTriangles(sm);
                if (tris.Length == 0) break;
                Vector3 sum = Vector3.zero;
                foreach (int ti in tris) sum += loc[ti];
                var nose = sum / tris.Length;
                var mouthN = nose + new Vector3(0f, -h * 0.065f, h * 0.005f);
                world = go.transform.TransformPoint(mouthN);
                headBone = hi >= 0 && bones[hi] != null ? bones[hi] : go.transform;
                return true;
            }
            if (best < 0) return false;
            var mouth = loc[best] + new Vector3(0f, -h * 0.07f, -h * 0.02f);
            world = go.transform.TransformPoint(mouth);
            headBone = hi >= 0 && bones[hi] != null ? bones[hi] : go.transform;
            return true;
        }

        CozyLabel NameTag(Transform puppy, int i)
        {
            var tag = CozyUI.Label("NameTag_" + PuppyNames[i], PuppyNames[i], 26, CozyUI.Ink, new Color(1f, 1f, 1f, 0.88f), CollarColors[i]);
            tag.transform.SetParent(puppy, false);
            tag.follow = puppy;
            tag.followOffset = new Vector3(0f, 0.42f, 0f);
            tag.faceTarget = head;
            return tag;
        }

        /// Faza de căutare: Pisicuța Spirit, bulele care plutesc în fața ochilor, Bulele-Miraj și (opțional) Lătrătorul.
        public void SpawnGuessExtras()
        {
            if (!running || head == null || extrasOn) return;
            extrasOn = true;

            if (includeBarker)
            {
                var barker = Graybox.Corgi("BarkerPuppy_Biscuit", "corgi_barker");
                var br = barker.AddComponent<BarkerRunner>();
                br.head = head;
                br.floorY = floorY;
                br.intensity = intensity;
                barker.transform.position = br.InitialSpot();
                Track(barker, 0.15f, true);

                // mingea lui Biscuit: o ține în gură, din când în când ți-o aduce și te roagă s-o arunci
                var ball = BuildBall();
                br.ball = ball.transform;
                Track(ball, 0f, false);
                var ask = CozyUI.Label("BiscuitAsk", "Biscuit: „Aruncă-mi mingea!”\n<size=40>țintește mingea + pinch</size>", 30, CozyUI.Ink, new Color(1f, 0.97f, 0.9f, 0.96f), CozyUI.Gold);
                ask.follow = barker.transform;
                ask.followOffset = new Vector3(0f, 0.55f, 0f);
                ask.faceTarget = head;
                ask.gameObject.SetActive(false);
                spawned.Add(ask.gameObject);
                br.ask = ask;
                br.onOffer = () =>
                {
                    bool first = !ballOfferedOnce;
                    ballOfferedOnce = true;
                    if (OnBallOffered != null) OnBallOffered(first);
                };
                barkerRun = br;
            }

            var cat = Graybox.SpiritCat("Neon Spirit Cat");
            var cf = cat.AddComponent<CatFlight>();
            cf.head = head;
            cf.speed = intensity;
            Track(cat, 0.12f, false);

            /// Bule care plutesc în fața ochilor în timpul ghicirii (ocluzie vizuală).
            int n = Mathf.RoundToInt(bubbleCount * intensity);
            var bubbleMat = CozyFx.TransparentMat(new Color(0.85f, 0.93f, 1f, 0.45f));
            for (int i = 0; i < n; i++)
            {
                var b = new GameObject("Bubble");
                float size = Random.Range(0.035f, 0.075f);
                Graybox.Prim(PrimitiveType.Sphere, b.transform, Vector3.zero, Vector3.one * size, bubbleMat);
                // reflexie mică, ca să arate a bulă de săpun
                Graybox.Prim(PrimitiveType.Sphere, b.transform, new Vector3(-size * 0.22f, size * 0.22f, -size * 0.3f), Vector3.one * size * 0.22f, CozyFx.TransparentMat(new Color(1f, 1f, 1f, 0.8f)));
                var f = b.AddComponent<BubbleFloater>();
                f.head = head;
                b.transform.position = f.Spot();
                spawned.Add(b);
                bubbles.Add(new PopBubble { go = b, radius = Mathf.Max(0.05f, size * 0.5f + 0.02f) });
            }

            if (types.Count > 0)
            {
                int m = Mathf.Max(1, Mathf.RoundToInt(2f * intensity));
                for (int i = 0; i < m; i++)
                {
                    var bub = Graybox.Bubble("MirageBubble", new Color(0.7f, 0.9f, 1f), 0.11f);
                    var copy = Graybox.TreasureByType(types[Random.Range(0, types.Count)], false, false);
                    copy.transform.SetParent(bub.transform, false);
                    copy.transform.localPosition = new Vector3(0f, -0.03f, 0f);
                    copy.transform.localScale = Vector3.one * 0.35f;
                    bub.transform.position = MirageSpot();
                    var f = bub.AddComponent<BubbleFloater>();
                    f.head = head;
                    f.mirage = true;
                    f.anchor = bub.transform.position;
                    Track(bub, 0f, false);
                    bubbles.Add(new PopBubble { go = bub, radius = 0.14f, mirage = true });
                }
            }
        }

        static GameObject BuildBall()
        {
            var ball = new GameObject("BiscuitBall");
            Graybox.Prim(PrimitiveType.Sphere, ball.transform, Vector3.zero, Vector3.one * 0.075f, Graybox.MakeMat(new Color(1f, 0.45f, 0.5f)));
            // dungă aurie + luciu, ca o minge de jucărie
            Graybox.Prim(PrimitiveType.Sphere, ball.transform, Vector3.zero, new Vector3(0.077f, 0.022f, 0.077f), Graybox.MakeMat(new Color(1f, 0.85f, 0.4f)));
            Graybox.Prim(PrimitiveType.Sphere, ball.transform, new Vector3(-0.015f, 0.02f, -0.02f), Vector3.one * 0.018f, CozyFx.TransparentMat(new Color(1f, 1f, 1f, 0.75f)));
            foreach (var c in ball.GetComponentsInChildren<Collider>()) Destroy(c);
            return ball;
        }

        /// Raza mâinii / mouse-ului pe mingea lui Biscuit (doar când așteaptă s-o arunci). Pinch / click = aruncă.
        public bool BallHeld => running && !frozen && barkerRun != null && barkerRun.Held;

        /// Mingea ținută în mână urmează raza; întoarce true în cadrul în care a fost aruncată.
        public bool UpdateHeldBall(Ray ray, bool holding, bool click)
        {
            if (!BallHeld) return false;
            if (!barkerRun.UpdateHeld(ray, holding, click)) return false;
            BallThrows++;
            return true;
        }

        public bool BallUnderRay(Ray ray, bool click, out Vector3 point)
        {
            point = default;
            if (!running || frozen || barkerRun == null || barkerRun.ball == null || !barkerRun.WaitingForThrow) return false;
            var c = barkerRun.ball.position;
            var oc = c - ray.origin;
            float t = Vector3.Dot(oc, ray.direction);
            if (t < 0.05f || (oc - ray.direction * t).magnitude > 0.14f) return false;
            point = c;
            if (click) barkerRun.Grab();
            return true;
        }

        /// Doar pentru test (F7 în Editor): aruncă mingea ca și cum ai fi țintit-o.
        public bool DebugThrowBall(Vector3 dir)
        {
            if (!running || frozen || barkerRun == null || !barkerRun.WaitingForThrow) return false;
            if (!barkerRun.Throw(dir)) return false;
            BallThrows++;
            return true;
        }

        IEnumerator GrowIn(Transform t)
        {
            for (float e = 0f; e < 0.4f; e += Time.deltaTime)
            {
                if (t == null) yield break;
                t.localScale = Vector3.one * Mathf.SmoothStep(0f, 1f, e / 0.4f);
                yield return null;
            }
            if (t != null) t.localScale = Vector3.one;
        }

        /// Raza mâinii / mouse-ului pe o bulă de săpun: întoarce true dacă e țintită (și o sparge la pinch / click).
        public bool PopUnderRay(Ray ray, bool click, out Vector3 point)
        {
            point = default;
            if (!running || frozen) return false;
            int best = -1;
            float bestT = float.MaxValue;
            for (int i = 0; i < bubbles.Count; i++)
            {
                var b = bubbles[i];
                if (b == null || b.go == null || !b.go.activeInHierarchy) continue;
                var oc = b.go.transform.position - ray.origin;
                float t = Vector3.Dot(oc, ray.direction);
                if (t < 0.05f) continue;
                float dist = (oc - ray.direction * t).magnitude;
                if (dist <= b.radius && t < bestT)
                {
                    bestT = t;
                    best = i;
                }
            }
            if (best < 0) return false;
            var bb = bubbles[best];
            point = bb.go.transform.position;
            if (click)
            {
                Pop(bb);
                return true;
            }
            return true;
        }

        void Pop(PopBubble b)
        {
            if (b == null || b.go == null) return;
            var at = b.go.transform.position;
            PopCount++;
            CozyFx.Burst(at, new Color(0.85f, 0.95f, 1f), 16, 0.5f, 0.016f);
            CozyFx.Burst(at, new Color(1f, 0.9f, 0.98f), 10, 0.35f, 0.012f);
            AudioDirector.Sfx("pop", at, 0.8f, Random.Range(0.95f, 1.15f));
            AudioDirector.Sfx("chime", at, 0.18f, 1.7f);
            Confetti(at, head);
            b.go.SetActive(false);
            b.respawnAt = Time.time + bubbleRespawnSeconds;
        }

        /// Confetti pastelat discret: la locul bulei sparte și o mică ploaie deasupra jucătorului.
        public static void Confetti(Vector3 at, Transform head)
        {
            Color[] cols =
            {
                new Color(1f, 0.7f, 0.8f), new Color(0.7f, 0.86f, 1f), new Color(1f, 0.9f, 0.6f), new Color(0.72f, 0.92f, 0.78f), new Color(0.85f, 0.76f, 1f)
            };
            for (int i = 0; i < cols.Length; i++)
                CozyFx.Burst(at, cols[i], 5, 0.7f, 0.012f, null, 0.35f);
            if (head != null)
            {
                var above = head.position + head.forward * 0.5f + Vector3.up * 0.45f;
                for (int i = 0; i < cols.Length; i++)
                    CozyFx.Burst(above + Random.insideUnitSphere * 0.25f, cols[i], 3, 0.25f, 0.01f, null, 0.25f);
            }
        }

        void Track(GameObject go, float lift, bool puppy)
        {
            spawned.Add(go);
            if (puppy) puppies.Add(go);
            gaze.Add(new GazeTarget { t = go.transform, lift = lift });
        }

        Vector3 MirageSpot()
        {
            for (int tries = 0; tries < 12; tries++)
            {
                var fwd = head.forward;
                fwd.y = 0f;
                if (fwd.sqrMagnitude < 0.01f) fwd = Vector3.forward;
                fwd.Normalize();
                var dir = Quaternion.Euler(0f, Random.Range(-45f, 45f), 0f) * fwd;
                var p = new Vector3(head.position.x, 0f, head.position.z) + dir * Random.Range(1f, 1.8f);
                p.y = floorY + Random.Range(0.9f, 1.5f);
                bool ok = true;
                for (int i = 0; i < positions.Count; i++)
                {
                    var d = positions[i] - p;
                    d.y = 0f;
                    if (d.magnitude < 0.6f) ok = false;
                }
                if (ok) return p;
            }
            return head.position + head.forward * 1.2f + Vector3.up * 0.2f;
        }

        void Update()
        {
            if (!running || frozen || head == null) return;
            for (int i = 0; i < bubbles.Count; i++)
            {
                var b = bubbles[i];
                if (b == null || b.go == null || b.go.activeSelf || b.respawnAt < 0f || Time.time < b.respawnAt) continue;
                b.respawnAt = -1f;
                var f = b.go.GetComponent<BubbleFloater>();
                if (b.mirage)
                {
                    var spot = MirageSpot();
                    b.go.transform.position = spot;
                    if (f != null) f.anchor = spot;
                }
                else if (f != null) b.go.transform.position = f.Spot();
                b.go.SetActive(true);
                StartCoroutine(GrowIn(b.go.transform));
            }
            bool any = false;
            for (int i = gaze.Count - 1; i >= 0; i--)
            {
                var g = gaze[i];
                if (g.t == null)
                {
                    gaze.RemoveAt(i);
                    continue;
                }
                var target = g.t.position + Vector3.up * g.lift;
                bool looking = Vector3.Angle(head.forward, target - head.position) < lookAngle;
                if (looking && !g.looking) distractionLookCount++;
                g.looking = looking;
                if (looking) any = true;
            }
            if (any) distractionLookSeconds += Time.deltaTime;
        }

        public void TakeCounters(out int count, out float seconds)
        {
            count = distractionLookCount;
            seconds = distractionLookSeconds;
            distractionLookCount = 0;
            distractionLookSeconds = 0f;
        }

        public void ResetCounters()
        {
            distractionLookCount = 0;
            distractionLookSeconds = 0f;
        }

        public void Freeze()
        {
            if (!running || frozen) return;
            frozen = true;
            for (int i = 0; i < spawned.Count; i++)
            {
                if (spawned[i] == null) continue;
                var bs = spawned[i].GetComponentsInChildren<MonoBehaviour>();
                for (int j = 0; j < bs.Length; j++) bs[j].enabled = false;
            }
            // la Pătura Moale haosul dispare complet (înainte cățeii adormeau pe loc, uneori chiar în fața ta);
            // Resume() îi recreează, iar Debriefing-ul îi curăță oricum
            for (int i = 0; i < spawned.Count; i++)
                if (spawned[i] != null) spawned[i].SetActive(false);
        }

        public void Resume(float newIntensity)
        {
            if (!running || head == null) return;
            int stage = puppyStage;
            bool extras = extrasOn;
            var pet = (bool[])petted.Clone();
            Begin(head, floorY, positions, types, newIntensity);
            for (int i = 0; i < 3; i++) petted[i] = pet[i];
            for (int i = 0; i < stage; i++) SpawnPuppy(i);
            if (extras) SpawnGuessExtras();
        }

        public void Clear()
        {
            for (int i = 0; i < spawned.Count; i++)
                if (spawned[i] != null) Destroy(spawned[i]);
            spawned.Clear();
            puppies.Clear();
            gaze.Clear();
            bubbles.Clear();
            for (int i = 0; i < 3; i++)
            {
                puppyObjs[i] = null;
                tags[i] = null;
            }
            puppyStage = 0;
            extrasOn = false;
            running = false;
            frozen = false;
        }

        void OnDestroy()
        {
            Clear();
        }

        public static void Lay(Transform t, bool lying)
        {
            var marker = t.GetComponent<LyingMarker>();
            bool isLying = marker != null;
            if (lying == isLying) return;
            // model din Blender cu Sleep_Lay: îl adoarme animația, nu mai rotim rădăcina pe o parte
            var na = t.GetComponent<NativeAnim>();
            if (na != null && na.HasSleep)
            {
                if (lying) t.gameObject.AddComponent<LyingMarker>();
                else Destroy(marker);
                na.SetSleeping(lying);
                return;
            }
            float yaw = t.eulerAngles.y;
            if (lying)
            {
                t.gameObject.AddComponent<LyingMarker>();
                t.rotation = Quaternion.Euler(0f, yaw, 90f);
                t.position += Vector3.up * 0.08f;
            }
            else
            {
                Destroy(marker);
                t.rotation = Quaternion.Euler(0f, yaw, 0f);
                t.position -= Vector3.up * 0.08f;
            }
        }
    }

    public sealed class LyingMarker : MonoBehaviour
    {
    }

    public sealed class ZoomieRunner : MonoBehaviour
    {
        public Transform head;
        public float floorY;
        public float speed = 1.1f;
        public float radius = 0.55f;
        float angle;
        float stepTimer = 0.5f;

        void Update()
        {
            if (head == null) return;
            // tropăitul de lăbuțe pe parchet (audio 3D: se aude cum aleargă în jurul tău)
            stepTimer -= Time.deltaTime;
            if (stepTimer <= 0f)
            {
                stepTimer = Random.Range(1.4f, 2.6f);
                AudioDirector.Sfx("steps", transform.position, 0.5f, Random.Range(1.05f, 1.3f));
            }
            angle += speed / radius * Time.deltaTime;
            var c = new Vector3(head.position.x, floorY, head.position.z);
            var pos = c + new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle)) * radius;
            var tangent = new Vector3(-Mathf.Sin(angle), 0f, Mathf.Cos(angle));
            pos.y += Mathf.Abs(Mathf.Sin(Time.time * 12f)) * 0.03f;
            transform.position = pos;
            transform.rotation = Quaternion.LookRotation(tangent, Vector3.up);
        }
    }

    public sealed class ClingyNod : MonoBehaviour
    {
        public Transform head;
        NativeAnim native;

        float whineTimer = 2.5f;

        void Start()
        {
            native = GetComponent<NativeAnim>();
        }

        void Update()
        {
            if (head == null) return;
            // Fasolică „Lipicioasa” scâncește din când în când, cerând mângâieri (tentație emoțională)
            whineTimer -= Time.deltaTime;
            if (whineTimer <= 0f)
            {
                whineTimer = Random.Range(7f, 12f);
                AudioDirector.Sfx("whine", transform.position + Vector3.up * 0.2f, 0.45f, Random.Range(1.0f, 1.15f));
            }
            var d = head.position - transform.position;
            d.y = 0f;
            if (d.sqrMagnitude < 1e-4f) return;
            var yaw = Quaternion.LookRotation(d.normalized, Vector3.up);
            // dacă modelul are clipul Clingy_Nod, capul îl mișcă animația; aici doar se întoarce spre jucător
            float amp = native != null && native.HasSpecial ? 0f : 7f;
            var nod = Quaternion.Euler(Mathf.Sin(Time.time * 3.5f) * amp, 0f, 0f);
            transform.rotation = Quaternion.Slerp(transform.rotation, yaw * nod, 6f * Time.deltaTime);
        }
    }

    public sealed class CatFlight : MonoBehaviour
    {
        public Transform head;
        public float speed = 1f;
        float t;
        float yaw;
        bool init;

        Vector3 Pos(float tt, Quaternion frame)
        {
            return head.position + frame * new Vector3(Mathf.Sin(tt) * 0.85f, Mathf.Sin(2f * tt) * 0.3f - 0.05f, 1.5f);
        }

        void Update()
        {
            if (head == null) return;
            var fwd = head.forward;
            fwd.y = 0f;
            if (fwd.sqrMagnitude < 0.01f) fwd = Vector3.forward;
            float headYaw = Mathf.Atan2(fwd.x, fwd.z) * Mathf.Rad2Deg;
            if (!init)
            {
                yaw = headYaw;
                init = true;
            }
            yaw = Mathf.LerpAngle(yaw, headYaw, 0.8f * Time.deltaTime);
            t += Time.deltaTime * speed * 0.9f;
            var frame = Quaternion.Euler(0f, yaw, 0f);
            var p = Pos(t, frame);
            var dir = Pos(t + 0.05f, frame) - p;
            transform.position = p;
            if (dir.sqrMagnitude > 1e-6f)
                transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(dir.normalized, Vector3.up), 6f * Time.deltaTime);
        }
    }

    public sealed class BubbleFloater : MonoBehaviour
    {
        public Transform head;
        public bool mirage;
        public Vector3 anchor;
        float phase;

        void Awake()
        {
            phase = Random.value * 10f;
        }

        public Vector3 Spot()
        {
            var off = new Vector3(Random.Range(-0.4f, 0.4f), Random.Range(-0.35f, 0.15f), Random.Range(0.35f, 0.8f));
            return head.TransformPoint(off);
        }

        void Update()
        {
            if (head == null) return;
            if (mirage)
            {
                transform.position = anchor + new Vector3(Mathf.Sin(Time.time * 0.5f + phase) * 0.08f, Mathf.Sin(Time.time * 0.8f + phase) * 0.06f, Mathf.Cos(Time.time * 0.4f + phase) * 0.08f);
                transform.Rotate(0f, 20f * Time.deltaTime, 0f);
                return;
            }
            transform.position += (Vector3.up * 0.05f + new Vector3(Mathf.Sin(Time.time + phase), 0f, Mathf.Cos(Time.time * 0.7f + phase)) * 0.03f) * Time.deltaTime;
            // dacă a plecat din câmpul vizual, reapare în fața ochilor
            var local = head.InverseTransformPoint(transform.position);
            if (local.z < 0.25f || local.z > 1.2f || Mathf.Abs(local.x) > 0.7f || local.y > 0.5f)
                transform.position = Spot();
        }
    }

    /// <summary>
    /// Biscuit "Lătrătorul": aleargă în jurul jucătorului în spate / lateral (110°–250° față de privire),
    /// se oprește periodic, se întoarce spre jucător, latră 3D și scoate 3 inele sonore roz-aurii din botic.
    /// </summary>
    public sealed class BarkerRunner : MonoBehaviour
    {
        public Transform head;
        public float floorY;
        public float intensity = 1f;
        public float radius = 1.25f;
        public float minAngle = 110f;
        public float maxAngle = 250f;
        public float runSpeed = 1.15f;
        public Vector3 snoutLocal = new Vector3(0f, 0.21f, 0.26f);

        // ---- mingea: Biscuit vine în fața ta, o lasă jos și așteaptă s-o arunci; apoi fuge după ea și ți-o aduce
        public Transform ball;
        public CozyLabel ask;
        public System.Action onOffer;
        public float fetchCooldownMin = 9f, fetchCooldownMax = 14f;
        public float waitSeconds = 9f;
        public int maxThrowsPerVisit = 3;
        public bool WaitingForThrow => state == S.Wait && !ballInMouth && !ballFlying;
        /// Mingea e „în mâna” jucătorului: îi urmează raza până o arunci.
        public bool Held => state == S.Held;
        float grabTime;
        bool sticky;

        /// Pinch / click pe minge: o iei în mână (Biscuit așteaptă, dă din coadă).
        public bool Grab()
        {
            if (!WaitingForThrow) return false;
            state = S.Held;
            grabTime = Time.time;
            sticky = false;
            SetAsk(false);
            ball.localScale = Vector3.one;
            AudioDirector.Sfx("boop", ball.position, 0.5f, 1.4f);
            HappyWag();
            return true;
        }

        /// Cât ții mingea: stă în capătul razei. Când dai drumul (sau la următorul click, după un click scurt), o arunci
        /// în direcția în care țintești. Întoarce true dacă a fost aruncată acum.
        public bool UpdateHeld(Ray ray, bool holding, bool click)
        {
            if (state != S.Held || ball == null) return false;
            ball.position = Vector3.Lerp(ball.position, ray.origin + ray.direction * 0.55f, 1f - Mathf.Exp(-20f * Time.deltaTime));
            if (!holding && !sticky)
            {
                if (Time.time - grabTime < 0.25f) { sticky = true; return false; }   // click scurt: o ții până la următorul click
                return Throw(ray.direction);
            }
            if (sticky && click && Time.time - grabTime > 0.2f) return Throw(ray.direction);
            return false;
        }
        bool ballInMouth = true, ballFlying;
        float fetchIn, flyT, chaseDelay, wagIn, whineIn;
        Vector3 dropSpot, flyFrom, flyTo, backSpot;
        int throwsThisVisit;
        bool firstVisit;

        enum S { Run, Turn, Bark, Rest, ToDrop, Wait, Held, Chase, Back }
        S state = S.Run;
        float rel, targetRel, yawRef, timer;
        bool init;
        Quaternion turnFrom;
        float turnT;
        static readonly Color Pink = new Color(1f, 0.55f, 0.78f, 1f);
        static readonly Color Gold = new Color(1f, 0.85f, 0.4f, 1f);

        float HeadYaw()
        {
            var f = head.forward;
            f.y = 0f;
            if (f.sqrMagnitude < 0.01f) return yawRef;
            return Mathf.Atan2(f.x, f.z) * Mathf.Rad2Deg;
        }

        Vector3 Pos(float r)
        {
            var dir = Quaternion.Euler(0f, yawRef + r, 0f) * Vector3.forward;
            return new Vector3(head.position.x, floorY, head.position.z) + dir * radius;
        }

        void Init()
        {
            if (init || head == null) return;
            init = true;
            yawRef = HeadYaw();
            rel = Random.Range(minAngle, maxAngle);
            PickTarget();
            timer = RunTime();
            fetchIn = 0.05f;   // prima dată vine IMEDIAT cu mingea, cum începe căutarea (altfel apucai să ghicești tot înainte)
            firstVisit = true;
        }

        float FetchCooldown()
        {
            return Random.Range(fetchCooldownMin, fetchCooldownMax) / Mathf.Clamp(intensity, 0.4f, 1f);
        }

        /// Un loc pe podea în fața jucătorului, ușor lateral, unde Biscuit lasă mingea.
        Vector3 FrontSpot()
        {
            var f = head.forward;
            f.y = 0f;
            if (f.sqrMagnitude < 0.01f) f = Vector3.forward;
            var dir = Quaternion.Euler(0f, Random.Range(-22f, 22f), 0f) * f.normalized;
            return new Vector3(head.position.x, floorY, head.position.z) + dir * Random.Range(0.85f, 1.05f);
        }

        /// Merge spre p pe podea; întoarce true când a ajuns.
        bool MoveTo(Vector3 p, float speed, float dt)
        {
            p.y = floorY;
            var cur = new Vector3(transform.position.x, floorY, transform.position.z);
            var move = p - cur;
            float d = move.magnitude;
            if (d < 0.04f)
            {
                transform.position = p;
                return true;
            }
            var next = Vector3.MoveTowards(cur, p, speed * dt);
            transform.position = next + Vector3.up * Mathf.Abs(Mathf.Sin(Time.time * 11f)) * 0.025f;
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(move / d, Vector3.up), 10f * dt);
            return false;
        }

        void FaceHead(float dt)
        {
            var to = head.position - transform.position;
            to.y = 0f;
            if (to.sqrMagnitude > 1e-4f)
                transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(to.normalized, Vector3.up), 6f * dt);
        }

        void SetAsk(bool on)
        {
            if (ask != null && ask.gameObject.activeSelf != on) ask.gameObject.SetActive(on);
        }

        void UpdateBall(float dt)
        {
            if (ball == null) return;
            if (ballInMouth)
            {
                ball.position = transform.TransformPoint(snoutLocal + new Vector3(0f, -0.05f, 0.03f));
                return;
            }
            if (!ballFlying) return;
            flyT += dt / 0.65f;
            float k = Mathf.Clamp01(flyT);
            ball.position = Vector3.Lerp(flyFrom, flyTo, k) + Vector3.up * Mathf.Sin(k * Mathf.PI) * 0.55f;
            ball.Rotate(Vector3.right, 720f * dt, Space.Self);
            if (k >= 1f)
            {
                ballFlying = false;
                ball.position = flyTo;
                AudioDirector.Sfx("boop", flyTo, 0.5f, Random.Range(1.1f, 1.3f));
            }
        }

        /// Aruncarea mingii în direcția în care țintești (pe orizontală), la 2–2.8 m.
        public bool Throw(Vector3 dir)
        {
            if (!WaitingForThrow && state != S.Held) return false;
            dir.y = 0f;
            if (dir.sqrMagnitude < 1e-4f) dir = transform.forward;
            dir.Normalize();
            flyFrom = ball.position;
            flyTo = new Vector3(flyFrom.x, floorY + 0.04f, flyFrom.z) + dir * Random.Range(1.4f, 2f);
            flyT = 0f;
            ballFlying = true;
            ball.localScale = Vector3.one;
            throwsThisVisit++;
            SetAsk(false);
            state = S.Chase;
            chaseDelay = 0.08f;
            AudioDirector.Sfx("boop", flyFrom, 0.7f, 1f);
            AudioDirector.Sfx("bark_yappy", transform.TransformPoint(snoutLocal), 0.6f, 1.2f);
            HappyWag();
            return true;
        }

        void HappyWag()
        {
            var w = GetComponent<HappyWag>();
            if (w == null) w = gameObject.AddComponent<HappyWag>();
            w.Play();
        }

        void GoBack()
        {
            SetAsk(false);
            rel = Random.Range(minAngle, maxAngle);
            backSpot = Pos(rel);
            throwsThisVisit = 0;
            fetchIn = FetchCooldown();
            state = S.Back;
        }

        public Vector3 InitialSpot()
        {
            Init();
            return head != null ? Pos(rel) : transform.position;
        }

        float RunTime()
        {
            return Random.Range(2.2f, 4f) / Mathf.Clamp(intensity, 0.4f, 1f);
        }

        void PickTarget()
        {
            for (int i = 0; i < 8; i++)
            {
                targetRel = Random.Range(minAngle, maxAngle);
                if (Mathf.Abs(targetRel - rel) > 40f) return;
            }
        }

        void Update()
        {
            if (head == null) return;
            Init();
            float dt = Time.deltaTime;
            yawRef = Mathf.LerpAngle(yawRef, HeadYaw(), 0.6f * dt);
            UpdateBall(dt);
            if (ball != null && state == S.Run)
            {
                fetchIn -= dt;
                if (fetchIn <= 0f)
                {
                    dropSpot = FrontSpot();
                    Debug.Log($"[MindThePaws] Biscuit pleacă să-ți aducă mingea, din {transform.position} spre {dropSpot}");
                    // se anunță din spate: lătrat vesel + scârțâit de jucărie, apoi vine în fugă
                    AudioDirector.Sfx("bark_yappy", transform.TransformPoint(snoutLocal), 0.8f, 1.2f);
                    AudioDirector.Sfx("boop", transform.TransformPoint(snoutLocal), 0.6f, 1.35f);
                    StartCoroutine(Ring(0));
                    state = S.ToDrop;
                }
            }
            switch (state)
            {
                case S.ToDrop:
                    if (MoveTo(dropSpot, runSpeed * 2.6f, dt))
                    {
                        // lasă mingea în fața lui, chiar lângă tine
                        ballInMouth = false;
                        var p = transform.TransformPoint(new Vector3(0f, 0f, 0.3f));
                        ball.position = new Vector3(p.x, floorY + 0.04f, p.z);
                        AudioDirector.Sfx("bark_yappy", transform.TransformPoint(snoutLocal), 0.55f, 1.25f);
                        HappyWag();
                        SetAsk(true);
                        Debug.Log($"[MindThePaws] Biscuit a adus mingea: {ball.position} (cap: {head.position})");
                        if (onOffer != null) onOffer();
                        state = S.Wait;
                        timer = firstVisit ? waitSeconds + 6f : waitSeconds;   // prima dată te așteaptă mai mult
                        firstVisit = false;
                        wagIn = 1.5f;
                        whineIn = 3.5f;
                    }
                    break;
                case S.Held:
                    FaceHead(dt);
                    wagIn -= dt;
                    if (wagIn <= 0f) { HappyWag(); wagIn = 1.6f; }
                    break;
                case S.Wait:
                    FaceHead(dt);
                    // mingea „respiră” ușor, ca să se vadă că poate fi aruncată
                    ball.localScale = Vector3.one * (1f + 0.15f * (0.5f + 0.5f * Mathf.Sin(Time.time * 6f)));
                    timer -= dt;
                    wagIn -= dt;
                    whineIn -= dt;
                    if (wagIn <= 0f) { HappyWag(); wagIn = 2.2f; }
                    if (whineIn <= 0f)
                    {
                        AudioDirector.Sfx("whine", transform.TransformPoint(snoutLocal), 0.35f, Random.Range(1.05f, 1.2f));
                        whineIn = 4f;
                    }
                    if (timer <= 0f)
                    {
                        // nu i-ai aruncat-o: o ia înapoi și pleacă (fără supărare)
                        ball.localScale = Vector3.one;
                        ballInMouth = true;
                        GoBack();
                    }
                    break;
                case S.Chase:
                    chaseDelay -= dt;
                    if (chaseDelay > 0f) { FaceHead(dt); break; }
                    if (MoveTo(ball.position, runSpeed * 2.8f, dt) && !ballFlying)
                    {
                        ballInMouth = true;
                        if (throwsThisVisit >= maxThrowsPerVisit) GoBack();
                        else
                        {
                            dropSpot = FrontSpot();
                            state = S.ToDrop;
                        }
                    }
                    break;
                case S.Back:
                    if (MoveTo(backSpot, runSpeed, dt))
                    {
                        PickTarget();
                        timer = RunTime();
                        state = S.Run;
                    }
                    break;
                case S.Run:
                {
                    float angSpeed = runSpeed * Mathf.Clamp(intensity, 0.4f, 1f) / radius * Mathf.Rad2Deg;
                    float prev = rel;
                    rel = Mathf.MoveTowards(rel, targetRel, angSpeed * dt);
                    if (Mathf.Abs(rel - targetRel) < 0.5f) PickTarget();
                    var p = Pos(rel);
                    var move = p - transform.position;
                    move.y = 0f;
                    transform.position = p + Vector3.up * Mathf.Abs(Mathf.Sin(Time.time * 11f)) * 0.025f;
                    if (move.sqrMagnitude > 1e-6f && Mathf.Abs(rel - prev) > 1e-4f)
                        transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(move.normalized, Vector3.up), 10f * dt);
                    timer -= dt;
                    if (timer <= 0f)
                    {
                        state = S.Turn;
                        turnFrom = transform.rotation;
                        turnT = 0f;
                        transform.position = Pos(rel);
                    }
                    break;
                }
                case S.Turn:
                {
                    turnT += dt / 0.35f;
                    var to = head.position - transform.position;
                    to.y = 0f;
                    if (to.sqrMagnitude > 1e-4f)
                        transform.rotation = Quaternion.Slerp(turnFrom, Quaternion.LookRotation(to.normalized, Vector3.up), Mathf.SmoothStep(0f, 1f, turnT));
                    if (turnT >= 1f)
                    {
                        state = S.Bark;
                        timer = 1.1f;
                        StartCoroutine(BarkRoutine());
                    }
                    break;
                }
                case S.Bark:
                    timer -= dt;
                    if (timer <= 0f)
                    {
                        state = S.Rest;
                        timer = 0.4f;
                    }
                    break;
                case S.Rest:
                    timer -= dt;
                    if (timer <= 0f)
                    {
                        state = S.Run;
                        timer = RunTime();
                        PickTarget();
                    }
                    break;
            }
        }

        IEnumerator BarkRoutine()
        {
            var basePos = transform.position;
            var snout = transform.TransformPoint(snoutLocal);
            AudioDirector.Sfx(Random.value < 0.5f ? "bark_yappy" : "bark", snout, 0.9f, Random.Range(0.95f, 1.12f));
            for (int i = 0; i < 3; i++)
            {
                StartCoroutine(Ring(i));
                // mic salt la fiecare "ham"
                for (float e = 0f; e < 0.15f; e += Time.deltaTime)
                {
                    if (state != S.Bark) break;
                    transform.position = basePos + Vector3.up * Mathf.Sin(e / 0.15f * Mathf.PI) * 0.03f;
                    yield return null;
                }
            }
            if (state == S.Bark) transform.position = basePos;
        }

        IEnumerator Ring(int index)
        {
            var snout = transform.TransformPoint(snoutLocal);
            var lr = CozyFx.Circle("BarkRing", transform, 0.04f, 0.012f, Color.white);
            var g = new Gradient();
            var a = index % 2 == 0 ? Pink : Gold;
            var b = index % 2 == 0 ? Gold : Pink;
            lr.transform.position = snout;
            var toHead = head.position - snout;
            if (toHead.sqrMagnitude < 1e-4f) toHead = transform.forward;
            lr.transform.rotation = Quaternion.LookRotation(toHead.normalized, Vector3.up);
            var travel = toHead.normalized * 0.35f;
            const float dur = 0.9f;
            for (float e = 0f; e < dur; e += Time.deltaTime)
            {
                if (lr == null) yield break;
                float k = e / dur;
                float ease = 1f - (1f - k) * (1f - k);
                CozyFx.SetCircle(lr, Mathf.Lerp(0.04f, 0.42f, ease));
                lr.transform.position = snout + travel * ease;
                lr.widthMultiplier = Mathf.Lerp(0.016f, 0.004f, k);
                float alpha = 1f - k;
                g.SetKeys(
                    new[] { new GradientColorKey(a, 0f), new GradientColorKey(b, 0.5f), new GradientColorKey(a, 1f) },
                    new[] { new GradientAlphaKey(alpha, 0f), new GradientAlphaKey(alpha, 1f) });
                lr.colorGradient = g;
                yield return null;
            }
            if (lr != null) Destroy(lr.gameObject);
        }
    }

    /// <summary>Dă din codiță și se fâțâie de bucurie ~1.2 s (merge și pe modele fără codiță).</summary>
    public sealed class HappyWag : MonoBehaviour
    {
        Transform tail;
        Quaternion tailBase;
        Vector3 axis = Vector3.up;
        float left;

        public void Play()
        {
            if (tail == null)
            {
                foreach (var tr in GetComponentsInChildren<Transform>(true))
                    if (string.Equals(tr.name, "Tail", System.StringComparison.OrdinalIgnoreCase)) { tail = tr; tailBase = tr.localRotation; break; }
                // osul „tail” din Blender are axa Y de-a lungul cozii → dă din coadă în jurul lui Z; cubul graybox, în jurul lui Y
                axis = GetComponent<NativeAnim>() != null ? Vector3.forward : Vector3.up;
            }
            left = 1.2f;
            enabled = true;
        }

        void LateUpdate()
        {
            if (left <= 0f) return;
            left -= Time.deltaTime;
            float k = Mathf.Clamp01(left / 1.2f);
            float s = Mathf.Sin(Time.time * 28f);
            if (tail != null) tail.localRotation = (GetComponent<NativeAnim>() != null ? tail.localRotation : tailBase) * Quaternion.AngleAxis(s * 40f * k, axis);
            transform.rotation = transform.rotation * Quaternion.Euler(0f, Mathf.Sin(Time.time * 14f) * 6f * k * Time.deltaTime * 30f, 0f);
            if (left <= 0f && tail != null) tail.localRotation = tailBase;
        }
    }
}
