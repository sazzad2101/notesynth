import sys; sys.path.insert(0, "/home/claude/ns"); sys.path.insert(0, "/home/claude/ns/tests")
import conftest as T
import test_ask as TA
import test_screens as TS
from notesynth import db as D
from notesynth.services import synthesis as S, uploads as UP, questions as Q, ask as A, topics as TP, studyaids as SA


class OCR:
    def read(self, data): return "TCP three-way handshake: SYN, SYN-ACK, ACK\nUDP = connectionless"


class RW:
    def json_obj(self, prompt, **k): return {"question": "Why does TCP need three messages to open a connection?"}


class TopicLLM:
    def json_obj(self, prompt, **k):
        import re
        qs = re.findall(r"^(\d+)\. (.*)$", prompt.split("QUESTIONS:")[1].split("Group the questions")[0], re.M)
        sub = [int(n) for n, t in qs if "/2" in t or "subnet" in t.lower() or "hosts" in t.lower()]
        udp = [int(n) for n, t in qs if "udp" in t.lower()]
        other = [int(n) for n, t in qs if int(n) not in sub + udp]
        return {"topics": [
            {"label": "Hosts per subnet", "summary": "Students asked how to work out the number of usable hosts from a prefix such as /26 or /27, and why two addresses are subtracted.",
             "examples": ["How many usable hosts does a /26 network have?", "Why are two addresses left out when counting hosts?"], "ids": sub},
            {"label": "Choosing UDP over TCP", "summary": "Students asked when UDP is preferred to TCP, with video calls and online games as examples.",
             "examples": ["When is UDP a better choice than TCP?", "Why do real-time apps such as video calls use UDP?"], "ids": udp},
            {"label": "Hubs and switches", "summary": "Students asked how a hub differs from a switch.", "examples": ["How is a hub different from a switch?"], "ids": other}]}


SA.MIN_STUDENTS = 1   # demo corpus has few word-for-word repeats; show every point here
D.init_engine()
llm = TS.MergeLLM()
S.ENGINES = (llm, T.fake_split, T.fake_probs, T.fake_sim)
import re as _re
def quick_sim(texts):           # dev only: word overlap, fast (the real app uses MiniLM)
    sets = [set(_re.findall(r"[a-z0-9]+", t.lower())) for t in texts]
    q = sets[0]
    row = [len(q & s) / (len(q | s) or 1) + 0.25 for s in sets]
    return [row] + [[0.0] * len(texts) for _ in texts[1:]]
A.ENGINES, TP.LLM, SA.LLM = (llm, quick_sim), TopicLLM(), llm
UP.OCR, Q.LLM = OCR(), RW()
import uvicorn
from notesynth.api.main import app
uvicorn.run(app, port=8000, log_level="warning")
