"""
Central configuration. Everything that can vary lives here so no other
module hardcodes paths, keys, or pipeline numbers.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
SCRIPTS_DIR = STORAGE_DIR / "scripts"
AUDIO_DIR = STORAGE_DIR / "audio"
IMAGES_DIR = STORAGE_DIR / "images"
VIDEOS_DIR = STORAGE_DIR / "videos"
THUMBS_DIR = STORAGE_DIR / "thumbnails"
TOPICS_DIR = STORAGE_DIR / "topics"
TOPIC_POOL_PATH = TOPICS_DIR / "topic_pool.json"
ANALYTICS_DIR = STORAGE_DIR / "analytics"
ANALYTICS_CACHE_FILE = ANALYTICS_DIR / "channel_performance.json"
CLEANUP_STATE_FILE = STORAGE_DIR / "cleanup_state.json"
DB_PATH = STORAGE_DIR / "queue.db"

# Channel intro clip, prepended to every generated episode. Drop a file
# with this exact name in the project's main folder (next to config.py).
# You can swap the file for a different one later (different resolution/
# frame-rate/codec is fine) as long as the filename stays the same --
# video_assembler.prepend_intro() re-encodes both the intro and the
# episode to a common format before joining them, so it isn't relying on
# the intro already matching the episode's format byte-for-byte.
INTRO_VIDEO_PATH = BASE_DIR / "Intro_Full.mp4"

# Mild background music bed, mixed under every episode's narration. Drop a
# file with this exact name in the project's main folder (next to
# config.py). It loops automatically to match each video's length, however
# long that turns out to be, so any music file length works. See
# video_assembler.add_background_music() for the volume/mixing details.
BACKGROUND_MUSIC_PATH = BASE_DIR / "Background_Music.mp3"

# Upbeat cheerful children's background music for Shorts
SHORTS_BACKGROUND_MUSIC_PATH = BASE_DIR / "Shorts_Background_Music.mp3"
# Strict maximum duration in seconds for YouTube Shorts (< 180s)
SHORTS_MAX_DURATION = float(os.getenv("SHORTS_MAX_DURATION", "178.0"))

for d in (SCRIPTS_DIR, AUDIO_DIR, IMAGES_DIR, VIDEOS_DIR, THUMBS_DIR, TOPICS_DIR, ANALYTICS_DIR):
    d.mkdir(parents=True, exist_ok=True)

# --- LLM ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# --- YouTube ---
YOUTUBE_CLIENT_SECRET_FILE = BASE_DIR / os.getenv("YOUTUBE_CLIENT_SECRET_FILE", "youtube_client_secret.json")
YOUTUBE_TOKEN_FILE = BASE_DIR / os.getenv("YOUTUBE_TOKEN_FILE", "youtube_token.json")
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

# --- Telegram (optional) ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# --- Pipeline knobs ---
VIDEOS_PER_DAY = int(os.getenv("VIDEOS_PER_DAY", "2"))
VIDEO_TARGET_MINUTES = float(os.getenv("VIDEO_TARGET_MINUTES", "6"))
CHANNEL_MADE_FOR_KIDS = os.getenv("CHANNEL_MADE_FOR_KIDS", "true").lower() == "true"

# =============================================================================
# THE LITTLE WHY -- brand configuration
# "Every little thing has a WHY." Dada (blue penguin) and friends turn
# everyday questions into character-driven mini-mysteries with a real
# explanation at the end. See Dada_The_Liitle_why.docx for the full brand
# bible this config implements.
# =============================================================================

# Each entry is one everyday-mystery episode premise. Unlike a generic moral-
# story pool, these aren't interchangeable -- each names a specific,
# concrete phenomenon, which is what the brand bible means by "evergreen and
# naturally supports hundreds of topics" without episodes reading as reskins
# of each other.
TOPIC_POOL = [
    # --- Weather & sky ---
    "Why does it smell different after rain?",
    "Why do puddles splash when we jump in them?",
    "Why do raindrops make circles in puddles?",
    "Why does the wind blow?",
    "Why do clouds change shape?",
    "Why does a rainbow have seven colors?",
    "Why do we sometimes see a double rainbow?",
    "Why does it get dark at night?",
    "Why do storms make loud booming sounds?",
    "Why do we feel sleepy on a hot day?",
    "Why does snow squeak when we walk on it?",
    "Why does snow melt when the sun comes out?",
    "Why do we wear warm clothes in winter?",
    "Why do raindrops slide down the window?",
    "Why do leaves dance in the wind?",
    "Why do snowmen melt in the sun?",
    "Why does the sun rise in the morning?",
    "Why do tornadoes spin?",
    "Why do puddles show our reflection?",
    "Why does the sky turn pink in the morning?",
    "Why are clouds white and fluffy?",
    "Why does hot air rise?",
    "Why does a cold glass get wet on the outside?",
    "Why does the ground get muddy after rain?",
    "Why do we squint in bright sunlight?",
    "Why is rain sometimes soft and sometimes heavy?",
    "Why does a rainbow need both sun and rain?",
    "Why do snowflakes melt on our hands?",
    "Why is beach sand hot at noon but cool at night?",
    "Why are the days longer in summer?",

    # --- Body ---
    "Why do we cough?",
    "Why do we get a headache?",
    "Why does our heart beat?",
    "Why do we get thirsty?",
    "Why do we cry?",
    "Why do we get the giggles?",
    "Why do we get butterflies in our tummy?",
    "Why do we feel full after eating?",
    "Why do our feet fall asleep?",
    "Why do we get a stitch when we run?",
    "Why do we get out of breath when we run?",
    "Why do we get tired?",
    "Why do some people have dimples?",
    "Why does it tingle when we hit our funny bone?",
    "Why do we have eyelashes?",
    "Why do our eyes water when we yawn?",
    "Why do we see stars when we rub our eyes?",
    "Why do we get a lump when we bump our head?",
    "Why do people have different skin colors?",
    "Why do people have different eye colors?",
    "Why do we grow taller?",
    "Why do we have bones?",
    "Why do we have muscles?",
    "Why is some hair curly and some hair straight?",
    "Why do we feel sleepy after lunch?",
    "Why do some people talk in their sleep?",
    "Why do we get a sore throat?",
    "Why do we get a fever when we're sick?",
    "Why do our hands get cold?",
    "Why do we have ear wax?",
    "Why do we have ears?",
    "Why do our cheeks turn red in cold weather?",
    "Why do we shiver when we're cold?",
    "Why can we smell things?",
    "Why do we have a nose?",
    "Why do we get a lump in our throat when we're sad?",
    "Why do we have a voice?",
    "Why do we get chills at a scary story?",
    "Why does it hurt when we get a cut?",
    "Why do mosquito bites itch?",
    "Why does our tummy feel funny on a swing?",
    "Why do we need to brush our teeth?",
    "Why do we need to wash our hands?",
    "Why do we need to eat vegetables?",
    "Why are most people right-handed?",

    # --- Animals ---
    "Why do cats knead with their paws?",
    "Why do dogs sniff everything?",
    "Why do dogs bury bones?",
    "Why do cats sleep so much?",
    "Why do dogs lick us?",
    "Why do cats meow at us?",
    "Why do dogs howl at the moon?",
    "Why do cats love boxes?",
    "Why do cows moo?",
    "Why do pigs roll in mud?",
    "Why do sheep have wool?",
    "Why do goats climb mountains?",
    "Why do lions roar?",
    "Why do tigers have stripes?",
    "Why do leopards have spots?",
    "Why do monkeys swing in trees?",
    "Why do gorillas beat their chests?",
    "Why do whales sing?",
    "Why do whales spray water?",
    "Why do fish swim in groups?",
    "Why do fish have scales?",
    "Why do seahorse dads carry the babies?",
    "Why do jellyfish sting?",
    "Why do starfish have five arms?",
    "Why do hermit crabs change shells?",
    "Why do flamingos stand on one leg?",
    "Why are flamingos pink?",
    "Why do parrots talk?",
    "Why do eagles fly so high?",
    "Why do ducks quack?",
    "Why do geese fly in a V shape?",
    "Why do dogs tilt their heads?",
    "Why do hummingbirds flap so fast?",
    "Why do bees do a waggle dance?",
    "Why do butterflies have colorful wings?",
    "Why do spiders spin webs?",
    "Why do mosquitoes buzz around our ears?",
    "Why do moths fly to lights?",
    "Why do worms come out in the rain?",
    "Why do beavers build dams?",
    "Why do polar bears have white fur?",
    "Why do pandas eat bamboo?",
    "Why do koalas sleep so much?",
    "Why do hedgehogs curl into a ball?",
    "Why do skunks stink?",

    # --- Food & kitchen ---
    "Why do some foods taste spicy?",
    "Why does pizza cheese stretch?",
    "Why do pancakes puff up in the pan?",
    "Why do marshmallows puff up when we toast them?",
    "Why don't oil and water mix?",
    "Why do pickles taste sour?",
    "Why does salt make food taste better?",
    "Why does sugar disappear in water?",
    "Why does a tea bag turn water brown?",
    "Why does soup stay hot for so long?",
    "Why do cookies get crunchy?",
    "Why does whipped cream get fluffy?",
    "Why do french fries get crispy?",
    "Why does water boil?",
    "Why do we blow on hot food?",
    "Why is a watermelon so juicy?",
    "Why do raisins wrinkle?",
    "Why does mint feel cold in our mouth?",
    "Why does a microwave heat our food?",
    "Why does a fridge keep food cold?",
    "Why does bread go stale?",
    "Why does spaghetti stick together?",
    "Why do some foods taste bitter?",

    # --- Everyday physics & objects ---
    "Why is slime so stretchy?",
    "Why does oobleck turn hard when we squeeze it?",
    "Why do lava lamps blob up and down?",
    "Why do soap bubbles float?",
    "Why are bubbles round?",
    "Why do glow sticks glow?",
    "Why do some things glow in the dark?",
    "Why can magnets push each other away?",
    "Why does a compass point north?",
    "Why does a yo-yo come back up?",
    "Why do dominoes knock each other down?",
    "Why does a ball roll downhill?",
    "Why do wet clothes dry in the sun?",
    "Why do some things sink and others float?",
    "Why does a straw let us drink?",
    "Why does a spoon look bent in water?",
    "Why does a magnifying glass make things look big?",
    "Why do sunglasses help us see in the sun?",
    "Why do we look upside down in a spoon?",
    "Why does a flashlight make a beam?",
    "Why does our voice sound different on a recording?",
    "Why does a drum make such a loud sound?",
    "Why does a guitar string make music?",
    "Why do whistles whistle?",
    "Why does a trampoline make us bounce?",
    "Why do we go so fast on a slide?",
    "Why do cars need fuel?",
    "Why do airplanes fly?",
    "Why do helicopters spin?",
    "Why do parachutes slow us down?",
    "Why does a boomerang come back?",
    "Why does a hot-air balloon rise?",
    "Why can a remote control work from far away?",
    "Why does ice stick to our fingers?",

    # --- Space ---
    "Why can we sometimes see the moon in the daytime?",
    "Why does the sun set?",
    "Why do we have day and night?",
    "Why does the moon glow?",
    "Why do comets have tails?",
    "Why do shooting stars shoot across the sky?",
    "Why is Jupiter so big?",
    "Why is Venus so hot?",
    "Why isn't Pluto a planet anymore?",
    "Why do eclipses happen?",
    "Why is space dark and silent?",
    "Why are there so many stars?",
    "Why do astronauts wear space suits?",
    "Why does the earth spin?",
    "Why does the moon go around the Earth?",

    # --- Nature (plants & ground) ---
    "Why do sunflowers follow the sun?",
    "Why do flowers have petals?",
    "Why do plants have roots?",
    "Why do trees have bark?",
    "Why do apples fall from trees?",
    "Why does a cactus have spines?",
    "Why do mushrooms grow after rain?",
    "Why do dandelion seeds fly away?",
    "Why do pine cones open and close?",
    "Why do waterfalls fall?",
    "Why do caves have pointy rocks?",
    "Why does the ocean have tides?",
    "Why can we hear the ocean in a seashell?",
    "Why do geysers shoot water into the air?",
    "Why do leaves have veins?",
    "Why does moss grow on trees?",
    "Why do coral reefs look so colorful?",
    "Why do icebergs float?",
    "Why do glaciers move?",
    "Why do fallen leaves turn into soil?",

    # --- Everyday-life objects ---
    "Why do elevators go up and down?",
    "Why does a toilet flush?",
    "Why does a vacuum cleaner suck up dirt?",
    "Why do washing machines spin?",
    "Why do we need soap to get clean?",
    "Why does toothpaste foam?",
    "Why do pens write?",
    "Why do TVs show pictures?",
    "Why does a camera take photos?",
    "Why does a microphone make us louder?",
    "Why do light switches turn lights on?",
    "Why are school buses yellow?",
    "Why do fire trucks have sirens?",
    "Why are stop signs red?",
    "Why do bicycles have two wheels?",
    "Why do we have zebra crossings?",
]

NARRATOR_VOICES = [
    "en-US-AriaNeural",
    "en-US-GuyNeural",
    "en-GB-SoniaNeural",
    "en-AU-NatashaNeural",
]
# A recognizable, consistent narrator voice is part of a show's identity
# the same way the art style is -- unlike the old generic pipeline (which
# rotated voices for variety), "The Little Why" uses one fixed voice by
# default. Change this to whichever of the four above you like best.
NARRATOR_VOICE = "en-US-GuyNeural"

# The brand bible is explicit that visual identity stays FIXED across every
# episode ("the same visual treatment across every episode") -- unlike the
# old generic-story pipeline, style is not rotated per video. What varies
# episode to episode is the mystery/topic, not the art direction.
VISUAL_STYLE = (
    "soft 3D storybook miniature world, polished cinematic Pixar-like 3D "
    "render, rounded appealing character designs with clear silhouettes, "
    "miniature handcrafted environments, warm cinematic lighting with soft "
    "shadows, rich but gentle color palette (not oversaturated), expressive "
    "faces and readable body language, simple uncluttered composition, "
    "shallow depth of field, high production value, professional children's "
    "animation studio quality"
)

# --- Cast (see assets/characters/*.png for reference portraits cropped
# from the brand bible; replace these files with better/official character
# turnarounds any time -- the reference-upload cache keys off file content,
# so a replaced file is picked up automatically on the next run) ---
CAST = {
    "dada": {
        "name": "Dada",
        "description": (
            "Dada, a small round curious blue penguin with a white belly, "
            "an orange/yellow scarf, a small brown satchel bag, and big "
            "expressive round eyes, holding or standing near his glowing "
            "blue question-mark 'Why Stone'"
        ),
        "personality": "curious, enthusiastic, brave, playful, asks lots of questions, sometimes guesses wrong and learns from it",
    },
    "quack": {
        "name": "Quack",
        "description": (
            "Quack, a small energetic yellow duck wearing an aviator cap "
            "and blue scarf"
        ),
        "personality": "energetic, optimistic, impulsive, jumps to conclusions, brings comedy and momentum",
    },
    "twins": {
        "name": "Lily & Lala",
        "description": (
            "Lily and Lala, two identical curious twin sheep with fluffy "
            "cream wool, one wearing a light purple dress and one wearing "
            "a pink dress"
        ),
        "personality": "curious, thoughtful, observant, notice small details others miss, gentle humor",
    },
}

# assets/characters/*.png are cropped directly from the brand bible
# infographic as starter references -- swap in cleaner official character
# sheets any time for better results.
CHARACTER_REFERENCE_IMAGES = {
    "dada": str(BASE_DIR / "assets" / "characters" / "dada_ref.png"),
    "quack": str(BASE_DIR / "assets" / "characters" / "quack_ref.png"),
    "twins": str(BASE_DIR / "assets" / "characters" / "twins_ref.png"),
}

# NOTE: reference-image-conditioned generation (nanobanana/kontext) was
# removed -- it was failing consistently (500 errors) and the retries it
# burned through were also triggering 429 rate-limit failures on the
# fallback flux call. Image generation now goes straight to flux, the one
# model that was actually working. See modules/image_generator.py.

# --- Episode formula (see brand bible: 7-beat structure, 4-7 minutes) ---
EPISODE_BEATS = [
    ("THE WHY", "0:00-0:15", "A strange event or question immediately creates curiosity."),
    ("THE GUESS", "0:15-0:45", "Dada proposes a funny or imperfect explanation."),
    ("THE INVESTIGATION", "0:45-2:30", "The friends explore, test ideas, and encounter clues."),
    ("THE WRONG ANSWER", "~2:30-3:00", "Their first explanation fails or proves incomplete."),
    ("THE DISCOVERY", "~3:00-4:30", "They find the real explanation through the adventure."),
    ("THE AHA!", "~4:30-5:30", "The science is explained simply and visually."),
    ("THE LITTLE WHY", "~5:30-6:00", "A new question or mystery appears, inviting the next episode."),
]