import os
from datetime import date
from typing import Any, TypedDict

import reflex as rx
from supabase import Client, create_client


class Profile(TypedDict):
    id: str
    display_name: str
    birth_date: str
    bio: str
    city: str
    gender: str
    interested_in: list[str] | str
    is_demo: bool


class Match(TypedDict):
    id: str
    person_id: str
    display_name: str
    city: str


class Message(TypedDict):
    id: str
    sender_id: str
    body: str
    created_at: str


def supabase_client(access_token: str | None = None, refresh_token: str | None = None) -> Client:
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_KEY", "").strip()
    if not url or not key:
        raise RuntimeError("إعدادات Supabase غير مكتملة على الخادم.")
    client = create_client(url, key)
    if access_token and refresh_token:
        client.auth.set_session(access_token, refresh_token)
    return client


class AppState(rx.State):
    email: str = ""
    password: str = ""
    display_name: str = ""
    birth_date: str = ""
    city: str = ""
    gender: str = "woman"
    interested_in: str = "man"
    bio: str = ""
    access_token: str = ""
    refresh_token: str = ""
    user_id: str = ""
    current_profile: dict[str, Any] = {}
    profiles: list[Profile] = []
    matches: list[Match] = []
    messages: list[Message] = []
    selected_match_id: str = ""
    message_text: str = ""
    status: str = ""
    busy: bool = False
    tab: str = "discover"

    @rx.event
    def set_tab(self, value: str):
        self.tab = value if value in {"discover", "matches", "messages"} else "discover"
        if self.tab == "discover":
            self.load_discover()
        elif self.tab == "matches":
            self.load_matches()

    def set_email(self, value: str):
        self.email = value.strip()

    def set_password(self, value: str):
        self.password = value

    def set_display_name(self, value: str):
        self.display_name = value

    def set_birth_date(self, value: str):
        self.birth_date = value

    def set_city(self, value: str):
        self.city = value

    def set_gender(self, value: str):
        self.gender = value

    def set_interested_in(self, value: str):
        self.interested_in = value

    def set_bio(self, value: str):
        self.bio = value

    def set_message_text(self, value: str):
        self.message_text = value

    def _client(self) -> Client:
        return supabase_client(self.access_token, self.refresh_token)

    @rx.event
    def sign_up(self):
        if not self.email or len(self.password) < 8:
            self.status = "أدخل بريداً إلكترونياً وكلمة مرور من 8 أحرف على الأقل."
            return
        self.busy = True
        try:
            client = supabase_client()
            result = client.auth.sign_up({"email": self.email, "password": self.password})
            session = result.session
            if session:
                self.access_token = session.access_token
                self.refresh_token = session.refresh_token
                self.user_id = result.user.id
                self.status = "تم إنشاء الحساب. أكمل ملفك الشخصي."
            else:
                self.status = "تم إرسال رسالة تأكيد إلى بريدك. أكّد البريد ثم سجّل الدخول."
        except Exception as exc:
            self.status = f"تعذر إنشاء الحساب: {exc}"
        finally:
            self.busy = False

    @rx.event
    def sign_in(self):
        if not self.email or not self.password:
            self.status = "أدخل البريد الإلكتروني وكلمة المرور."
            return
        self.busy = True
        try:
            result = supabase_client().auth.sign_in_with_password(
                {"email": self.email, "password": self.password}
            )
            self.access_token = result.session.access_token
            self.refresh_token = result.session.refresh_token
            self.user_id = result.user.id
            self.status = "مرحباً بك! جارٍ تحميل حسابك."
            self.load_account()
        except Exception as exc:
            self.status = f"تعذر تسجيل الدخول: {exc}"
        finally:
            self.busy = False

    @rx.event
    def load_account(self):
        if not self.access_token:
            return
        try:
            client = self._client()
            rows = client.table("profiles").select("*").eq("id", self.user_id).limit(1).execute().data
            if rows:
                self.current_profile = rows[0]
                self.display_name = rows[0].get("display_name", "")
                self.birth_date = str(rows[0].get("birth_date", ""))
                self.city = rows[0].get("city") or ""
                self.bio = rows[0].get("bio") or ""
                self.load_discover()
                self.load_matches()
            else:
                self.current_profile = {}
                self.status = "أنشئ ملفك الشخصي للبدء. المنصة مخصصة لمن هم 18 عاماً فأكثر."
        except Exception as exc:
            self.status = f"تعذر تحميل الحساب: {exc}"

    @rx.event
    def save_profile(self):
        if not self.access_token:
            self.status = "سجّل الدخول أولاً."
            return
        if len(self.display_name.strip()) < 2 or not self.birth_date or not self.city.strip():
            self.status = "أكمل الاسم وتاريخ الميلاد والمدينة."
            return
        try:
            birth = date.fromisoformat(self.birth_date)
            today = date.today()
            age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
            if age < 18:
                self.status = "يجب أن يكون عمرك 18 عاماً أو أكثر."
                return
            client = self._client()
            payload = {
                "id": self.user_id,
                "display_name": self.display_name.strip()[:40],
                "birth_date": self.birth_date,
                "city": self.city.strip()[:80],
                "gender": self.gender,
                "interested_in": [self.interested_in],
                "bio": self.bio.strip()[:500],
                "country_code": "DZ",
            }
            client.table("profiles").upsert(payload).execute()
            self.current_profile = payload
            self.status = "تم حفظ ملفك الشخصي بنجاح."
            self.load_discover()
            self.load_matches()
        except Exception as exc:
            self.status = f"تعذر حفظ الملف: {exc}"

    @rx.event
    def load_discover(self):
        if not self.access_token or not self.user_id:
            return
        try:
            client = self._client()
            real_rows = client.table("profiles").select(
                "id,display_name,birth_date,bio,city,gender,interested_in"
            ).neq("id", self.user_id).eq("country_code", "DZ").limit(40).execute().data
            demo_rows = client.table("demo_profiles").select(
                "id,display_name,birth_date,bio,city,gender,interested_in,is_demo"
            ).eq("is_demo", True).limit(10).execute().data
            combined = []
            for item in real_rows:
                item["is_demo"] = False
                combined.append(item)
            for item in demo_rows:
                item["is_demo"] = True
                combined.append(item)
            self.profiles = combined
            self.status = "هذه حسابات تجريبية معلّمة بوضوح، ولن تُرسل إليها إعجابات." if not real_rows else "تم تحديث الاقتراحات."
        except Exception as exc:
            self.status = f"تعذر تحميل الاقتراحات: {exc}"

    @rx.event
    def like_profile(self, profile_id: str, is_demo: bool = False):
        if is_demo:
            self.status = "هذا حساب تجريبي للعرض فقط، وليس شخصاً حقيقياً."
            return
        if not self.access_token:
            self.status = "سجّل الدخول أولاً."
            return
        try:
            client = self._client()
            client.table("likes").upsert(
                {"sender_id": self.user_id, "receiver_id": profile_id},
                on_conflict="sender_id,receiver_id",
            ).execute()
            reciprocal = client.table("likes").select("id").eq(
                "sender_id", profile_id
            ).eq("receiver_id", self.user_id).limit(1).execute().data
            if reciprocal:
                low, high = sorted([self.user_id, profile_id])
                client.table("matches").upsert(
                    {"user_low": low, "user_high": high},
                    on_conflict="user_low,user_high",
                ).execute()
                self.status = "إنها مطابقة متبادلة! يمكنكما بدء المحادثة."
                self.load_matches()
            else:
                self.status = "تم إرسال الإعجاب."
            self.profiles = [p for p in self.profiles if p.get("id") != profile_id]
        except Exception as exc:
            self.status = f"تعذر إرسال الإعجاب: {exc}"

    @rx.event
    def skip_profile(self, profile_id: str):
        self.profiles = [p for p in self.profiles if p.get("id") != profile_id]
        self.status = "تم تخطي الملف."

    @rx.event
    def load_matches(self):
        if not self.access_token:
            return
        try:
            client = self._client()
            rows = client.table("matches").select("*").or_(
                f"user_low.eq.{self.user_id},user_high.eq.{self.user_id}"
            ).execute().data
            other_ids = [
                row["user_high"] if row["user_low"] == self.user_id else row["user_low"]
                for row in rows
            ]
            people = []
            if other_ids:
                people = client.table("profiles").select(
                    "id,display_name,city"
                ).in_("id", other_ids).execute().data
            self.matches = [
                {"id": row["id"], "person_id": person["id"],
                 "display_name": person["display_name"], "city": person.get("city") or ""}
                for row in rows for person in people
                if person["id"] in (row["user_low"], row["user_high"])
                and person["id"] != self.user_id
            ]
        except Exception as exc:
            self.status = f"تعذر تحميل المطابقات: {exc}"

    @rx.event
    def show_matches(self):
        self.tab = "matches"
        self.load_matches()

    @rx.event
    def open_chat(self, match_id: str):
        self.selected_match_id = match_id
        self.tab = "messages"
        self.load_messages()

    @rx.event
    def load_messages(self):
        if not self.access_token or not self.selected_match_id:
            return
        try:
            rows = self._client().table("messages").select(
                "id,sender_id,body,created_at"
            ).eq("match_id", self.selected_match_id).order("created_at").limit(100).execute().data
            self.messages = rows
        except Exception as exc:
            self.status = f"تعذر تحميل الرسائل: {exc}"

    @rx.event
    def send_message(self):
        body = self.message_text.strip()
        if not body or not self.selected_match_id:
            return
        try:
            self._client().table("messages").insert({
                "match_id": self.selected_match_id,
                "sender_id": self.user_id,
                "body": body[:4000],
            }).execute()
            self.message_text = ""
            self.load_messages()
        except Exception as exc:
            self.status = f"تعذر إرسال الرسالة: {exc}"

    @rx.event
    def sign_out(self):
        self.access_token = ""
        self.refresh_token = ""
        self.user_id = ""
        self.current_profile = {}
        self.profiles = []
        self.matches = []
        self.messages = []
        self.selected_match_id = ""
        self.tab = "discover"
        self.status = "تم تسجيل الخروج."


def field(label: str, component):
    return rx.vstack(
        rx.text(label, color="#cbd5e1", font_size="13px", font_weight="600"),
        component,
        width="100%",
        spacing="1",
        align="start",
    )


def profile_card(profile: Profile):
    is_demo = profile["is_demo"]
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.box(
                    rx.text(profile["display_name"][0], font_size="34px", color="white", font_weight="800"),
                    width="76px", height="76px", border_radius="24px",
                    background="linear-gradient(135deg,#fb7185,#a78bfa)",
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.vstack(
                    rx.heading(profile["display_name"], size="5", color="white"),
                    rx.text(profile["city"], color="#a5b4fc", font_size="13px"),
                    rx.cond(is_demo, rx.badge("حساب تجريبي", color_scheme="purple"), rx.badge("عضو", color_scheme="green")),
                    align="start", spacing="1",
                ),
                align="center", width="100%",
            ),
            rx.text(profile["bio"], color="#cbd5e1", line_height="1.8", width="100%"),
            rx.cond(is_demo, rx.text("الحساب التجريبي للعرض فقط", color="#94a3b8", font_size="11px"), rx.text("")),
            rx.hstack(
                rx.button("تخطي", on_click=AppState.skip_profile(profile["id"]), variant="outline", color_scheme="gray", flex="1"),
                rx.button("إعجاب ♥", on_click=AppState.like_profile(profile["id"], is_demo), color_scheme="pink", flex="1"),
                width="100%",
            ),
            spacing="4", width="100%",
        ),
        padding="22px", border="1px solid #263248", border_radius="24px",
        background="linear-gradient(145deg,#151f33,#101827)", width="100%",
    )


def auth_panel():
    return rx.center(
        rx.vstack(
            rx.box(
                rx.text("♥", font_size="34px", color="white"),
                width="72px", height="72px", border_radius="24px",
                background="linear-gradient(135deg,#fb7185,#a78bfa)",
                display="flex", align_items="center", justify_content="center",
            ),
            rx.heading("مرحباً بك في HeartLink DZ", color="white", size="7", text_align="center"),
            rx.text("تعارف محترم يبدأ بتواصل حقيقي", color="#94a3b8", text_align="center"),
            field("البريد الإلكتروني", rx.input(value=AppState.email, on_change=AppState.set_email, placeholder="name@example.com", type="email", width="100%")),
            field("كلمة المرور", rx.input(value=AppState.password, on_change=AppState.set_password, placeholder="8 أحرف على الأقل", type="password", width="100%")),
            rx.hstack(
                rx.button("تسجيل الدخول", on_click=AppState.sign_in, loading=AppState.busy, color_scheme="pink", flex="1"),
                rx.button("إنشاء حساب", on_click=AppState.sign_up, loading=AppState.busy, variant="outline", color_scheme="gray", flex="1"),
                width="100%",
            ),
            rx.text(AppState.status, color="#fda4af", font_size="13px", text_align="center"),
            rx.text("للبالغين 18+ فقط • الجزائر", color="#64748b", font_size="12px"),
            width="100%", max_width="440px", padding="28px", spacing="4",
            background="#111827", border="1px solid #263248", border_radius="28px",
        ),
        min_height="80vh", padding="20px",
    )


def profile_setup():
    return rx.center(
        rx.vstack(
            rx.heading("أنشئ ملفك الشخصي", color="white", size="6"),
            rx.text("نحتاج بعض المعلومات لعرضك على أعضاء المنصة.", color="#94a3b8"),
            field("الاسم الظاهر", rx.input(value=AppState.display_name, on_change=AppState.set_display_name, width="100%")),
            field("تاريخ الميلاد (يجب أن يكون عمرك 18+)", rx.input(value=AppState.birth_date, on_change=AppState.set_birth_date, type="date", width="100%")),
            field("المدينة", rx.input(value=AppState.city, on_change=AppState.set_city, placeholder="بسكرة، الجزائر...", width="100%")),
            field("الجنس", rx.select(["woman", "man"], value=AppState.gender, on_change=AppState.set_gender, width="100%")),
            field("أبحث عن", rx.select(["man", "woman", "everyone"], value=AppState.interested_in, on_change=AppState.set_interested_in, width="100%")),
            field("نبذة قصيرة", rx.text_area(value=AppState.bio, on_change=AppState.set_bio, max_length=500, width="100%")),
            rx.button("حفظ الملف الشخصي", on_click=AppState.save_profile, color_scheme="pink", width="100%"),
            rx.text(AppState.status, color="#fda4af"),
            width="100%", max_width="520px", padding="24px",
            background="#111827", border="1px solid #263248", border_radius="24px", spacing="3",
        ),
        min_height="80vh", padding="20px",
    )


def main_app():
    return rx.vstack(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("♥", color="white", font_size="22px"), background="#ec4899", padding="8px 12px", border_radius="12px"),
                rx.heading("HeartLink", color="white", size="6"),
                align="center",
            ),
            rx.spacer(),
            rx.button("خروج", on_click=AppState.sign_out, variant="outline", color_scheme="gray", size="2"),
            width="100%", align="center",
        ),
        rx.text("تعارف جزائري • تواصل باحترام", color="#94a3b8", font_size="13px"),
        rx.hstack(
            rx.button("اكتشف", on_click=AppState.set_tab("discover"), color_scheme="pink", variant=rx.cond(AppState.tab == "discover", "solid", "outline")),
            rx.button("مطابقاتي", on_click=AppState.show_matches, color_scheme="pink", variant=rx.cond(AppState.tab == "matches", "solid", "outline")),
            rx.button("الرسائل", on_click=AppState.set_tab("messages"), color_scheme="pink", variant="outline"),
            width="100%", wrap="wrap",
        ),
        rx.text(AppState.status, color="#fda4af", font_size="13px"),
        rx.cond(
            AppState.tab == "discover",
            rx.vstack(
                rx.heading("أشخاص قد يشاركونك الاهتمامات", color="white", size="5"),
                rx.cond(
                    AppState.profiles.length() > 0,
                    rx.vstack(rx.foreach(AppState.profiles, profile_card), width="100%", spacing="3"),
                    rx.vstack(
                        rx.text("لا توجد ملفات جديدة حالياً.", color="#cbd5e1"),
                        rx.button("تحديث", on_click=AppState.load_discover, color_scheme="pink"),
                        align="center", padding="32px",
                    ),
                ),
                width="100%", spacing="4",
            ),
            rx.cond(
                AppState.tab == "messages",
                rx.vstack(
                    rx.heading("المحادثة", color="white", size="5"),
                    rx.text("اختر محادثة من تبويب المطابقات، ثم أرسل رسالتك.", color="#94a3b8"),
                    rx.foreach(AppState.messages, lambda m: rx.box(
                        rx.text(m["body"], color="white"),
                        rx.text(m["created_at"], color="#94a3b8", font_size="10px"),
                        padding="12px", background="#1e293b", border_radius="12px", width="100%",
                    )),
                    rx.hstack(
                        rx.input(value=AppState.message_text, on_change=AppState.set_message_text, placeholder="اكتب رسالة...", flex="1"),
                        rx.button("إرسال", on_click=AppState.send_message, color_scheme="pink"),
                        width="100%",
                    ),
                    width="100%",
                ),
                rx.vstack(
                    rx.heading("مطابقاتك", color="white", size="5"),
                    rx.cond(
                        AppState.matches.length() > 0,
                        rx.vstack(rx.foreach(AppState.matches, lambda m: rx.hstack(
                            rx.vstack(rx.text(m["display_name"], color="white", font_weight="bold"), rx.text(m["city"], color="#94a3b8", font_size="12px"), align="start", flex="1"),
                            rx.button("مراسلة", on_click=AppState.open_chat(m["id"]), color_scheme="pink"),
                            padding="14px", background="#1e293b", border_radius="14px", width="100%",
                        )), width="100%"),
                        rx.text("لا توجد مطابقات بعد. أرسل إعجاباً وانتظر الإعجاب المتبادل.", color="#94a3b8"),
                    ),
                    width="100%",
                ),
            ),
        ),
        width="100%", max_width="760px", padding="22px", spacing="4",
    )


def index():
    return rx.box(
        rx.cond(
            AppState.access_token == "",
            auth_panel(),
            rx.cond(AppState.current_profile == {}, profile_setup(), main_app()),
        ),
        min_height="100vh", width="100%", direction="rtl",
        background="#0b1220",
        font_family="Arial, sans-serif",
    )


app = rx.App()
app.add_page(index, title="HeartLink DZ — تعارف جزائري", description="منصة تعارف جزائرية للبالغين")
