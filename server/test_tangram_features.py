import base64
import io
import json
import re
from pathlib import Path
import time
import unittest
from unittest.mock import patch
import wave
import numpy as np
from PIL import Image, ImageDraw
import image_processing
import service
import speech_recognition
import tangram


def jpeg(image):
    stream = io.BytesIO(); image.save(stream, "JPEG", quality=95)
    return base64.b64encode(stream.getvalue()).decode()


def audio(samples=16000):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as writer:
        writer.setnchannels(1); writer.setsampwidth(2); writer.setframerate(16000)
        writer.writeframes(np.zeros(samples, dtype="<i2").tobytes())
    return base64.b64encode(stream.getvalue()).decode()


class ForegroundTests(unittest.TestCase):
    def test_table_removed_while_colored_pieces_remain(self):
        image = Image.new("RGB", (320, 240), (166, 118, 70))
        draw = ImageDraw.Draw(image)
        draw.polygon([(40, 70), (110, 70), (40, 140)], fill=(20, 70, 230))
        draw.rectangle((180, 80, 235, 135), fill=(230, 20, 35))
        encoded, metadata = image_processing.isolate_pieces(jpeg(image))
        result = np.asarray(Image.open(io.BytesIO(base64.b64decode(encoded))))
        self.assertLess(abs(int(result[200, 160, 0]) - 46), 8)
        self.assertGreater(int(result[90, 55, 2]), 180)
        self.assertGreater(int(result[100, 200, 0]), 180)
        self.assertLess(metadata["retainedFraction"], .25)
        self.assertTrue({"blue", "red"}.issubset({item["color"] for item in metadata["candidates"]}))

    def test_table_inside_depth_mask_is_removed(self):
        image = Image.new("RGB", (320, 240), (46, 46, 46)); draw = ImageDraw.Draw(image)
        draw.rectangle((30, 25, 290, 215), fill=(166, 118, 70))
        draw.polygon([(90, 70), (150, 70), (90, 130)], fill=(15, 70, 230))
        encoded, metadata = image_processing.isolate_pieces(jpeg(image))
        result = np.asarray(Image.open(io.BytesIO(base64.b64decode(encoded))))
        self.assertLess(abs(int(result[180, 200, 0]) - 46), 8)
        self.assertGreater(int(result[85, 100, 2]), 180)

    def test_gray_only_image_does_not_invent_pieces(self):
        _, metadata = image_processing.isolate_pieces(jpeg(Image.new("RGB", (200, 200), (46, 46, 46))))
        self.assertEqual(metadata["candidates"], [])
        self.assertEqual(metadata["retainedFraction"], 0)

    def test_range_must_be_below_half_a_meter(self):
        frame = {"foreground": {"mode": "crop_depth", "cropX": 0, "cropY": 0, "cropWidth": 1, "cropHeight": 1, "depthMasked": True, "maxDistanceMetres": .5}}
        with self.assertRaises(ValueError): service.foreground_context(frame)
        frame["foreground"]["maxDistanceMetres"] = .45
        self.assertEqual(service.foreground_context(frame)["maxDistanceMetres"], .45)


class TargetAndDialogueTests(unittest.TestCase):
    def test_reference_library_is_complete(self):
        self.assertGreaterEqual(len(tangram.TARGETS), 29)
        for identifier in tangram.TARGETS:
            self.assertTrue(tangram.reference_bytes(identifier).startswith(b"\xff\xd8"))

    def test_generated_layouts_have_seven_nonoverlapping_pieces(self):
        import cv2
        from collections import Counter
        for identifier in ("square", "rectangle", "right_triangle", "parallelogram"):
            layout = tangram.TARGETS[identifier]["layout"]
            self.assertEqual(len(layout), 7)
            self.assertEqual(len(tangram.reference_plan(identifier)), 7)
            polygons = [np.array(item["vertices"], dtype=np.float32) for item in layout]
            total = sum(cv2.contourArea(p) for p in polygons)
            self.assertAlmostEqual(total, 16 if identifier == "square" else 8)
            roles = Counter(re.sub(r" \d+$", "", item["piece"]) for item in layout)
            self.assertEqual(roles, {"large triangle": 2, "small triangle": 2, "medium triangle": 1, "square": 1, "parallelogram": 1})
            for index, polygon in enumerate(polygons):
                for other in polygons[index + 1:]:
                    self.assertAlmostEqual(cv2.intersectConvexConvex(polygon, other)[0], 0, places=5)

    def test_target_choice_is_explicit_and_disambiguated(self):
        self.assertEqual(tangram.select_from_speech("Let's make a cat"), "cat")
        self.assertEqual(tangram.select_from_speech("I want to build a sleepy cat"), "sleepy_cat")
        self.assertEqual(tangram.select_from_speech("Make a boat"), "sailboat")
        self.assertIsNone(tangram.select_from_speech("Should I make a cat or a fish?"))
        self.assertIsNone(tangram.select_from_speech("What does a cat look like?"))

    def test_sessions_do_not_share_target_choice(self):
        a = tangram.session({"sessionId": "separate-a", "targetId": "cat"})
        b = tangram.session({"sessionId": "separate-b", "targetId": "rabbit"})
        self.assertEqual(a["targetId"], "cat"); self.assertEqual(b["targetId"], "rabbit")

    def test_spoken_consent_is_not_inferred_from_arbitrary_text(self):
        self.assertEqual(tangram.policy_signal("Yes, please"), "Accept")
        self.assertEqual(tangram.policy_signal("Not now"), "Later")
        self.assertEqual(tangram.policy_signal("Quiet"), "Quiet")
        self.assertEqual(tangram.policy_signal("Yes, but I want to move this piece myself"), "")

    def test_dialogue_receives_actual_reference_and_current_image(self):
        state = tangram.session({"sessionId": "dialogue-test", "targetId": "cat"})
        tangram.remember_frame(state, "current-image", {"candidates": []})
        with patch("service.generate", return_value={"reply": "Move a large triangle into the body first."}) as generate:
            result = service.chat({"sessionId": "dialogue-test", "text": "Why would I flip the parallelogram?", "targetId": "cat"})
        message = generate.call_args.args[0][0]
        self.assertEqual(message["images"][0], "current-image")
        self.assertEqual(base64.b64decode(message["images"][1]), tangram.reference_bytes("cat"))
        self.assertEqual(result["targetId"], "cat")

    def test_missing_current_image_is_not_misrepresented(self):
        state = tangram.session({"sessionId": "missing-frame", "targetId": "cat"})
        tangram.remember_frame(state, "old-image", {})
        with patch("service.generate", return_value={"reply": "Please bring the pieces into view."}) as generate:
            service.chat({"sessionId": "missing-frame", "text": "Where should this go?", "targetId": "cat", "imageUnavailable": True})
        message = generate.call_args.args[0][0]
        self.assertNotIn("old-image", message.get("images", []))
        self.assertIn('"freshCurrentImage": false', message["content"])

    def test_voice_policy_commands_bypass_model(self):
        with patch("service.generate") as generate:
            result = service.chat({"sessionId": "policy-test", "targetId": "", "text": "quiet"})
        self.assertEqual(result["signal"], "Quiet"); generate.assert_not_called()

    def test_reference_steps_advance_only_on_explicit_progress(self):
        state = tangram.session({"sessionId": "step-test", "targetId": "cat"})
        first = tangram.coached_command(state, "help")
        self.assertIn("Step 1 of 7", first)
        self.assertIn("lower right", first)
        self.assertEqual(tangram.coached_command(state, "repeat"), first)
        self.assertEqual(state["stepIndex"], 0)
        self.assertIn("Step 2 of 7", tangram.coached_command(state, "done"))
        self.assertIn("Step 1 of 7", tangram.coached_command(state, "go back"))

    def test_last_step_requests_verification_instead_of_claiming_success(self):
        state = tangram.session({"sessionId": "finish-test", "targetId": "square"})
        for _ in range(7): tangram.coached_command(state, "done")
        final = tangram.step_hint(state)
        self.assertIn("Verify all seven", final)
        self.assertNotIn("completed", final.lower())
        self.assertEqual(state["stepIndex"], 7)


class SpeechTests(unittest.TestCase):
    def test_silence_does_not_generate_a_transcript(self):
        with patch("speech_recognition.get_model") as model:
            self.assertEqual(speech_recognition.transcribe(audio())["text"], "")
        model.assert_not_called()

    def test_invalid_and_short_audio_rejected(self):
        for value in (base64.b64encode(b"invalid").decode(), audio(100)):
            with self.assertRaises(ValueError): speech_recognition.decode_audio(value)

    def test_pcm_duration_and_samples_are_preserved(self):
        samples = speech_recognition.decode_audio(audio())
        self.assertEqual(samples.shape, (16000,))
        self.assertEqual(float(samples.max()), 0)


if __name__ == "__main__": unittest.main()
