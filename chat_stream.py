"""Incremental DeepSeek event stream, with a JSON fallback for non-streaming responses."""
import json


class Answer:
    def __init__(self):
        self.buffer = bytearray()
        self.total = 0
        self.text = ""
        self.done = self.streaming = self.truncated = False

    def feed(self,chunk,final=False):
        self.total += len(chunk)
        if self.total>262144:
            raise ValueError("response too large")
        self.buffer.extend(chunk)
        # Wait for an entire UTF-8 line, even when a packet ends inside a character.
        if not self.streaming and self.buffer.lstrip().startswith(b"{"):
            if final:
                self.choice(json.loads(self.buffer)["choices"][0],"message")
                self.done = True
            return
        while b"\n" in self.buffer or (final and self.buffer):
            raw,_,self.buffer = self.buffer.partition(b"\n")
            line = raw.strip()
            if not line or line.startswith(b":"):
                continue
            if not line.startswith(b"data:"):
                raise ValueError("unexpected event")
            self.streaming = True
            data = line[5:].strip()
            if data==b"[DONE]":
                self.done = True
                continue
            if self.done:
                raise ValueError("event after end")
            choices = json.loads(data)["choices"]
            if choices:
                self.choice(choices[0],"delta")

    def choice(self,choice,key):
        if not isinstance(choice,dict) or not isinstance(choice.get(key),dict):
            raise ValueError("invalid choice")
        reason = choice.get("finish_reason")
        if reason not in (None,"stop","length"):
            raise ValueError("generation interrupted")
        if reason=="length":
            self.truncated = True
        token = choice[key].get("content")
        if token is not None:
            if not isinstance(token,str) or len(self.text)+len(token)>12000:
                raise ValueError("invalid text")
            self.text += token

    def result(self):
        if not self.done or not self.text.strip():
            raise ValueError("incomplete reply")
        return self.text.strip()
