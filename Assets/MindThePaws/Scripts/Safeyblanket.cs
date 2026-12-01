using System.Collections;
using UnityEngine;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace MindThePaws
{
    public class SafetyBlanket : MonoBehaviour
    {
        public OVRCameraRig cameraRig;
        public Transform head;
        public bool armed = true;
        public float breatheSeconds = 4f;
        public int breatheCycles = 2;
        public float palmHoldSeconds = 1.2f;
        public Vector3 palmLocalNormal = Vector3.down;
        public bool flipPalmNormal;
        public float palmFacingAngle = 50f;

        public System.Action onStart;
        /// 1 = Continuă, 2 = Mergi la Debriefing, 3 = Haos mai blând.
        public System.Action<int> onFinish;
        public const int ChoiceContinue = 1, ChoiceDebrief = 2, ChoiceGentler = 3;

        public bool Running { get; private set; }
        public bool Choosing { get; private set; }
        public bool Hovering { get; private set; }
        public Vector3 HoverPoint { get; private set; }

        static readonly Color Gold = new Color(1f, 0.82f, 0.4f);

        OVRHand leftHand;
        float nextSearch;
        float holdTimer;
        GameObject wristOrb;
        GameObject hudRoot;
        Transform hudOrb;
        // cardul cozy al Păturii Moi: respirația, apoi meniul cu 3 opțiuni
        const float CardW = 900f, CardH = 800f, CardDistance = 0.9f;
        static readonly int[] ChoiceOfButton = { ChoiceContinue, ChoiceGentler, ChoiceDebrief };
        static readonly Color[] ChoiceColors = { CozyThemeArt.Turquoise, CozyThemeArt.PinkPill, new Color(0.8f, 0.76f, 1f) };
        Canvas card;
        RectTransform cardRoot, breathArea, breathCircle, breathGlow;
        CanvasGroup cardGroup;
        BoxCollider cardHit;
        UnityEngine.UI.Text cardKicker, cardTitle, cardBody, cardHint;
        readonly RectTransform[] choiceBtns = new RectTransform[3];
        readonly CozyUI.Panel[] choicePanels = new CozyUI.Panel[3];
        readonly BoxCollider[] choiceHit = new BoxCollider[3];
        readonly float[] choiceHover = new float[3];
        float cardAlpha, choiceShownAt;
        static Material onTopMat;
        bool cardSnap, cardRecenter;
        bool skip;
        int choice;

        Vector3 PalmNormalLocal()
        {
            return flipPalmNormal ? -palmLocalNormal : palmLocalNormal;
        }

        void Update()
        {
            if (head == null) return;
            if (Time.unscaledTime >= nextSearch)
            {
                FindLeftHand();
                nextSearch = Time.unscaledTime + 2f;
            }
            UpdateWrist();
            if (!armed || Running)
            {
                if (hudRoot != null) hudRoot.SetActive(false);
                holdTimer = 0f;
                return;
            }
            if (Triggered())
            {
                Begin();
                return;
            }
            bool facing = PalmFacing();
            holdTimer = facing ? holdTimer + Time.unscaledDeltaTime : Mathf.Max(0f, holdTimer - Time.unscaledDeltaTime * 2f);
            UpdateHud(facing);
            if (holdTimer >= palmHoldSeconds)
            {
                holdTimer = 0f;
                Begin();
            }
        }

        void FindLeftHand()
        {
            leftHand = null;
            var hs = FindObjectsByType<OVRHand>(FindObjectsSortMode.None);
            for (int i = 0; i < hs.Length; i++)
            {
                var h = hs[i];
                bool left = cameraRig != null && cameraRig.leftHandAnchor != null && h.transform.IsChildOf(cameraRig.leftHandAnchor);
                if (!left) left = h.name.ToLowerInvariant().Contains("left");
                if (left)
                {
                    leftHand = h;
                    break;
                }
            }
        }

        void UpdateWrist()
        {
            if (wristOrb == null)
            {
                wristOrb = new GameObject("BlanketWristOrb");
                Graybox.Prim(PrimitiveType.Sphere, wristOrb.transform, Vector3.zero, Vector3.one * 0.022f, Graybox.MakeMat(Gold));
            }
            bool show = armed && !Running && leftHand != null && leftHand.IsTracked;
            wristOrb.SetActive(show);
            if (show) wristOrb.transform.position = leftHand.transform.TransformPoint(-PalmNormalLocal() * 0.05f);
        }

        bool Triggered()
        {
#if ENABLE_INPUT_SYSTEM
            if (Keyboard.current != null && Keyboard.current.spaceKey.wasPressedThisFrame) return true;
#elif ENABLE_LEGACY_INPUT_MANAGER
            if (Input.GetKeyDown(KeyCode.Space)) return true;
#endif
            return OVRInput.GetDown(OVRInput.Button.Two, OVRInput.Controller.RTouch) ||
                   OVRInput.GetDown(OVRInput.Button.Two, OVRInput.Controller.LTouch);
        }

        bool PalmFacing()
        {
            if (leftHand == null || !leftHand.IsTracked) return false;
            var n = leftHand.transform.TransformDirection(PalmNormalLocal()).normalized;
            var toHead = head.position - leftHand.transform.position;
            if (toHead.magnitude > 0.8f) return false;
            if (Vector3.Angle(n, toHead) > palmFacingAngle) return false;
            return Vector3.Angle(head.forward, -toHead) < 60f;
        }

        void UpdateHud(bool facing)
        {
            if (hudRoot == null) BuildHud();
            hudRoot.SetActive(facing);
            if (facing) hudOrb.localScale = Vector3.one * (0.035f + 0.03f * Mathf.Clamp01(holdTimer / palmHoldSeconds));
        }

        void BuildHud()
        {
            hudRoot = new GameObject("BlanketHud");
            hudRoot.transform.SetParent(head, false);
            hudRoot.transform.localPosition = new Vector3(-0.2f, -0.17f, 0.65f);
            hudOrb = Graybox.Prim(PrimitiveType.Sphere, hudRoot.transform, Vector3.zero, Vector3.one * 0.035f, Graybox.MakeMat(Gold)).transform;
            var tm = CozyUI.Label("BlanketHudText", "Pătura Moale\n<size=40>ține palma spre tine</size>", 26, CozyUI.Ink, CozyUI.MoodFill(CozyMood.Blanket), CozyUI.Gold);
            tm.transform.SetParent(hudRoot.transform, false);
            tm.transform.localPosition = new Vector3(0f, -0.065f, 0f);
            tm.transform.localRotation = Quaternion.identity;
        }

        public void Begin()
        {
            if (Running || head == null) return;
            Running = true;
            Choosing = false;
            Hovering = false;
            skip = false;
            choice = 0;
            if (hudRoot != null) hudRoot.SetActive(false);
            if (onStart != null) onStart();
            StartCoroutine(Sequence());
        }

        Vector3 FlatForward()
        {
            var f = head.forward;
            f.y = 0f;
            if (f.sqrMagnitude < 0.01f) f = Vector3.forward;
            return f.normalized;
        }

        IEnumerator Sequence()
        {
            BuildCard();
            ShowBreathing(true);
            for (int c = 0; c < breatheCycles && !skip; c++)
            {
                yield return Breathe(true, c);
                if (skip) break;
                yield return Breathe(false, c);
            }
            ShowBreathing(false);
            choiceShownAt = Time.unscaledTime;
            Choosing = true;
            while (choice == 0) yield return null;
            Choosing = false;
            Hovering = false;
            AudioDirector.Sfx2D("chime", 0.5f, 1.1f);
            DestroyCard();
            Running = false;
            if (onFinish != null) onFinish(choice);
        }

        IEnumerator Breathe(bool inhale, int cycle)
        {
            cardKicker.text = "Pătura Moale  ·  " + (cycle + 1) + "/" + breatheCycles;
            cardTitle.text = inhale ? "Inspiră..." : "Expiră...";
            for (float e = 0f; e < breatheSeconds && !skip; e += Time.unscaledDeltaTime)
            {
                float k = Mathf.Clamp01(e / breatheSeconds);
                k = k * k * (3f - 2f * k);
                float s = inhale ? Mathf.Lerp(0.45f, 1f, k) : Mathf.Lerp(1f, 0.45f, k);
                breathCircle.localScale = Vector3.one * s;
                breathGlow.localScale = Vector3.one * (0.55f + 0.6f * s);
                yield return null;
            }
        }

        // ------------------------------------------------------------ cardul cozy (respirație + meniu)

        static RectTransform AtTop(RectTransform rt, float y, float w, float h)
        {
            rt.anchorMin = rt.anchorMax = new Vector2(0.5f, 1f);
            rt.pivot = new Vector2(0.5f, 1f);
            rt.anchoredPosition = new Vector2(0f, -y);
            rt.sizeDelta = new Vector2(w, h);
            return rt;
        }

        void BuildCard()
        {
            DestroyCard();
            card = CozyUI.MakeCanvas("BlanketCard", null, new Vector2(CardW, CardH), 40);
            cardRoot = (RectTransform)card.transform;
            cardGroup = card.gameObject.AddComponent<CanvasGroup>();
            cardGroup.alpha = 0f;
            cardAlpha = 0f;
            CozyUI.MakeCard(cardRoot, Color.white, true, 1f);
            cardHit = CozyUI.AttachHitbox(cardRoot, 0f);

            cardKicker = CozyUI.Txt("Kicker", cardRoot, "Pătura Moale", 28, new Color(0.78f, 0.56f, 0.18f), TextAnchor.MiddleCenter, FontStyle.Bold);
            AtTop(cardKicker.rectTransform, 62f, CardW - 120f, 40f);
            cardTitle = CozyUI.Txt("Title", cardRoot, "Respirăm împreună", 56, CozyUI.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            AtTop(cardTitle.rectTransform, 104f, CardW - 120f, 76f);
            cardBody = CozyUI.Txt("Body", cardRoot, "Ești în siguranță. Ce vrei să facem acum?", 34, CozyUI.InkSoft, TextAnchor.MiddleCenter);
            AtTop(cardBody.rectTransform, 186f, CardW - 140f, 56f);

            // respirația: un cerc auriu care crește și scade, cu un halou moale în spate
            breathArea = CozyUI.Rect("Breath", cardRoot, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0f, -30f), new Vector2(480f, 480f));
            var glow2 = CozyUI.Img("GlowOuter", breathArea, CozyUI.Circle, new Color(1f, 0.85f, 0.5f, 0.18f), false);
            breathGlow = glow2.rectTransform;
            breathGlow.sizeDelta = new Vector2(480f, 480f);
            var glow1 = CozyUI.Img("GlowInner", breathGlow, CozyUI.Circle, new Color(1f, 0.85f, 0.5f, 0.28f), false);
            glow1.rectTransform.sizeDelta = new Vector2(380f, 380f);
            var core = CozyUI.Img("Core", breathArea, CozyUI.Circle, CozyUI.Gold, false);
            breathCircle = core.rectTransform;
            breathCircle.sizeDelta = new Vector2(300f, 300f);
            var shine = CozyUI.Img("Shine", breathCircle, CozyUI.Circle, new Color(1f, 1f, 1f, 0.45f), false);
            shine.rectTransform.sizeDelta = new Vector2(78f, 78f);
            shine.rectTransform.anchoredPosition = new Vector2(-62f, 68f);

            // meniul: 3 butoane-pastilă, unul sub altul
            string[] titles = { "Continuă", "Haos mai blând", "Mergi la Debriefing" };
            string[] subs = { "la fel ca înainte", "o treaptă mai puțin", "încheiem jocul aici" };
            for (int i = 0; i < 3; i++)
            {
                var b = AtTop(CozyUI.Rect("Choice" + i, cardRoot, Vector2.zero, Vector2.zero, Vector2.zero, Vector2.zero), 268f + i * 150f, 660f, 124f);
                choicePanels[i] = CozyUI.MakePill(b, ChoiceColors[i], 1f);
                var t = CozyUI.Txt("Label", b, titles[i], 40, CozyUI.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
                AtTop(t.rectTransform, 16f, 600f, 54f);
                var s = CozyUI.Txt("Sub", b, subs[i], 24, CozyUI.InkSoft, TextAnchor.MiddleCenter);
                AtTop(s.rectTransform, 70f, 600f, 36f);
                choiceHit[i] = CozyUI.AttachHitbox(b, 12f);
                choiceBtns[i] = b;
                choiceHover[i] = 0f;
            }

            cardHint = CozyUI.Txt("Hint", cardRoot, "", 22, new Color(0.6f, 0.55f, 0.68f), TextAnchor.MiddleCenter);
            cardHint.rectTransform.anchorMin = cardHint.rectTransform.anchorMax = new Vector2(0.5f, 0f);
            cardHint.rectTransform.pivot = new Vector2(0.5f, 0f);
            cardHint.rectTransform.anchoredPosition = new Vector2(0f, 40f);
            cardHint.rectTransform.sizeDelta = new Vector2(CardW - 120f, 34f);

            // cardul se desenează peste tot ce e în scenă (ceainic, grădină, mobilă virtuală): nu-l mai acoperă nimic
            if (onTopMat == null)
            {
                onTopMat = new Material(Canvas.GetDefaultCanvasMaterial());
                onTopMat.SetInt("unity_GUIZTestMode", (int)UnityEngine.Rendering.CompareFunction.Always);
            }
            foreach (var g in card.GetComponentsInChildren<UnityEngine.UI.Graphic>(true)) g.material = onTopMat;

            cardSnap = true;
            PlaceCard(0f);
        }

        void ShowBreathing(bool breathing)
        {
            if (card == null) return;
            breathArea.gameObject.SetActive(breathing);
            cardBody.gameObject.SetActive(!breathing);
            for (int i = 0; i < 3; i++) choiceBtns[i].gameObject.SetActive(!breathing);
            if (breathing)
            {
                cardHint.text = "pinch / click = sari peste";
            }
            else
            {
                cardKicker.text = "Pătura Moale";
                cardTitle.text = "Respirăm împreună";
                cardHint.text = "pinch / click pe o opțiune";
            }
        }

        void PlaceCard(float dt)
        {
            if (card == null || head == null) return;
            var f = FlatForward();
            var target = head.position + f * CardDistance + Vector3.down * 0.05f;
            if (cardSnap)
            {
                cardRoot.position = target;
                cardSnap = false;
            }
            else
            {
                // urmărire leneșă, ca la celelalte carduri: se mută doar dacă te întorci mult
                var toCard = cardRoot.position - head.position;
                if (Vector3.Angle(head.forward, toCard) > 28f || Mathf.Abs(toCard.magnitude - CardDistance) > 0.4f) cardRecenter = true;
                if (cardRecenter)
                {
                    cardRoot.position = Vector3.Lerp(cardRoot.position, target, 1f - Mathf.Exp(-3.5f * dt));
                    if ((cardRoot.position - target).sqrMagnitude < 0.0004f) cardRecenter = false;
                }
            }
            var d = cardRoot.position - head.position;
            if (d.sqrMagnitude > 1e-6f) cardRoot.rotation = Quaternion.LookRotation(d.normalized, Vector3.up);
        }

        void LateUpdate()
        {
            if (card == null) return;
            float dt = Time.unscaledDeltaTime;
            cardAlpha = Mathf.MoveTowards(cardAlpha, 1f, dt * 4f);
            cardGroup.alpha = cardAlpha;
            cardRoot.localScale = Vector3.one * CozyUI.PX * Mathf.Lerp(0.92f, 1f, Mathf.SmoothStep(0f, 1f, cardAlpha));
            PlaceCard(dt);
            for (int i = 0; i < 3; i++)
            {
                if (choicePanels[i] == null) continue;
                var c = ChoiceColors[i];
                choicePanels[i].SetColors(Color.Lerp(c, Color.Lerp(c, Color.white, 0.45f), choiceHover[i]), Color.clear);
                choiceBtns[i].localScale = Vector3.one * (1f + 0.05f * choiceHover[i]);
            }
        }

        void DestroyCard()
        {
            if (card != null) Destroy(card.gameObject);
            card = null;
            for (int i = 0; i < 3; i++)
            {
                choiceBtns[i] = null;
                choicePanels[i] = null;
                choiceHit[i] = null;
            }
        }

        public void Feed(Ray ray, bool click)
        {
            Hovering = false;
            if (!Running) return;
            if (!Choosing)
            {
                if (click) skip = true;
                return;
            }
            int hit = -1;
            Vector3 p = default;
            for (int i = 0; i < 3; i++)
            {
                if (choiceBtns[i] == null) continue;
                if (CozyUI.RayHitsUI(choiceBtns[i], choiceHit[i], ray, out p, 12f)) { hit = i; break; }
            }
            bool onCard = hit >= 0 || (cardRoot != null && CozyUI.RayHitsUI(cardRoot, cardHit, ray, out p));
            if (onCard)
            {
                Hovering = true;
                HoverPoint = p;
            }
            for (int i = 0; i < 3; i++)
                choiceHover[i] = Mathf.MoveTowards(choiceHover[i], i == hit ? 1f : 0f, Time.unscaledDeltaTime * 8f);
            // mică pauză, ca pinch-ul care a sărit peste respirație să nu aleagă din greșeală
            if (click && hit >= 0 && Time.unscaledTime - choiceShownAt > 0.5f) choice = ChoiceOfButton[hit];
        }

        void OnDestroy()
        {
            DestroyCard();
            if (wristOrb != null) Destroy(wristOrb);
            if (hudRoot != null) Destroy(hudRoot);
        }
    }
}
