
import { useState, useRef, useEffect } from "react";
import {
    generateVoiceLetter,
    submitVoiceGrievance,
    synthesizeSpeech,
    speakMalayalam,
} from "../api";
import { useLanguage } from "../context/LanguageContext";

export default function VoiceGrievance({ onResult, onClear }) {
    const { language } = useLanguage();
    const isMalayalam = language === "ml";

    const questions = isMalayalam
        ? [
            {
                key: "name",
                title: "പൂർണ്ണ പേര്",
                prompt: "ദയവായി നിങ്ങളുടെ പൂർണ്ണ പേര് പറയുക.",
                required: true,
            },
            {
                key: "address",
                title: "പൂർണ്ണ വിലാസം",
                prompt: "വീട്ടുപേര് അല്ലെങ്കിൽ നമ്പർ, പ്രദേശം, ജില്ല, പിൻകോഡ് എന്നിവ ഉൾപ്പെടെയുള്ള നിങ്ങളുടെ പൂർണ്ണ വിലാസം പറയുക.",
                required: true,
            },
            {
                key: "department",
                title: "ബന്ധപ്പെട്ട വകുപ്പ്",
                prompt: "ഈ പരാതി ഏത് വകുപ്പുമായി ബന്ധപ്പെട്ടതാണ്? അറിയില്ലെങ്കിൽ അറിയില്ലെന്ന് പറയാം.",
                required: false,
            },
            {
                key: "location",
                title: "പ്രശ്നം ഉണ്ടായ സ്ഥലം",
                prompt: "പ്രശ്നം ഉണ്ടായ സ്ഥലത്തിന്റെ പേര് അല്ലെങ്കിൽ വിലാസം പറയുക.",
                required: true,
            },
            {
                key: "description",
                title: "പരാതിയുടെ വിശദീകരണം",
                prompt: "നിങ്ങൾ നേരിടുന്ന പ്രശ്നം വിശദമായി വിവരിക്കുക.",
                required: true,
            },
            {
                key: "duration",
                title: "പ്രശ്നത്തിന്റെ കാലയളവ്",
                prompt: "ഈ പ്രശ്നം എപ്പോൾ ആരംഭിച്ചു? എത്ര കാലമായി തുടരുന്നു?",
                required: true,
            },
            {
                key: "additional",
                title: "മറ്റ് വിവരങ്ങൾ",
                prompt: "പരാതിയുമായി ബന്ധപ്പെട്ട് മറ്റെന്തെങ്കിലും പ്രധാന വിവരങ്ങൾ ചേർക്കാനുണ്ടോ? ഇല്ലെങ്കിൽ ഇല്ലെന്ന് പറയുക.",
                required: false,
            },
        ]
        : [
            {
                key: "name",
                title: "Full Name",
                prompt: "Please tell me your full name.",
                required: true,
            },
            {
                key: "address",
                title: "Complete Residential Address",
                prompt: "Please provide your complete residential address, including house name or number, locality, district and PIN code.",
                required: true,
            },
            {
                key: "department",
                title: "Related Department",
                prompt: "Which department is related to your complaint? If you do not know, you can say that you do not know.",
                required: false,
            },
            {
                key: "location",
                title: "Location of the Issue",
                prompt: "Please tell me the location where the problem occurred.",
                required: true,
            },
            {
                key: "description",
                title: "Complaint Description",
                prompt: "Please describe the problem you are facing in detail.",
                required: true,
            },
            {
                key: "duration",
                title: "Date or Duration",
                prompt: "When did this problem start, and how long has it continued?",
                required: true,
            },
            {
                key: "additional",
                title: "Additional Information",
                prompt: "Would you like to provide any other important information related to your complaint? If not, you can say no.",
                required: false,
            },
        ];

    const [answers, setAnswers] = useState({});
    const [currentStep, setCurrentStep] = useState(0);
    const [transcript, setTranscript] = useState("");
    const [interimTranscript, setInterimTranscript] = useState("");
    const [isListening, setIsListening] = useState(false);
    const [isSpeaking, setIsSpeaking] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [letter, setLetter] = useState("");
    const [letterGenerated, setLetterGenerated] = useState(false);
    const [collectionComplete, setCollectionComplete] = useState(false);

    const recognitionRef = useRef(null);
    const finalTranscriptRef = useRef("");
    const answersRef = useRef({});
    const speechRef = useRef(null);
    const audioRef = useRef(null);
    const audioUrlRef = useRef(null);
    

    const currentQuestion = questions[currentStep];

    useEffect(() => {
        return () => {
            if (recognitionRef.current) {
                recognitionRef.current.onend = null;
                recognitionRef.current.stop();
                recognitionRef.current = null;
            }

            if ("speechSynthesis" in window) {
                window.speechSynthesis.cancel();
            }
            if (audioRef.current) {
                audioRef.current.pause();
                audioRef.current = null;
            }

            if (audioUrlRef.current) {
                URL.revokeObjectURL(audioUrlRef.current);
                audioUrlRef.current = null;
            }
            if (audioRef.current) {
                audioRef.current.pause();
                audioRef.current.src = "";
                audioRef.current = null;
            }
        };
    }, []);

    
    async function speakQuestion(text) {
        // Stop any previous speech or audio.
        if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
        }

        if (audioRef.current) {
            audioRef.current.pause();
            audioRef.current = null;
        }

        if (audioUrlRef.current) {
            URL.revokeObjectURL(audioUrlRef.current);
            audioUrlRef.current = null;
        }

        setIsSpeaking(false);
        setError("");

        // Use BHASHINI for Malayalam.
        if (isMalayalam) {
            try {
                setIsSpeaking(true);

                const result = await speakMalayalam(text);

                const binary = atob(result.audio_base64);
                const bytes = new Uint8Array(binary.length);

                for (let i = 0; i < binary.length; i++) {
                    bytes[i] = binary.charCodeAt(i);
                }

                const blob = new Blob(
                    [bytes],
                    { type: result.mime_type || "audio/wav" }
                );

                const audioUrl = URL.createObjectURL(blob);
                audioUrlRef.current = audioUrl;

                const audio = new Audio(audioUrl);
                audioRef.current = audio;

                audio.onended = () => {
                    URL.revokeObjectURL(audioUrl);
                    audioUrlRef.current = null;
                    audioRef.current = null;
                    setIsSpeaking(false);
                };

                audio.onerror = () => {
                    URL.revokeObjectURL(audioUrl);
                    audioUrlRef.current = null;
                    audioRef.current = null;
                    setIsSpeaking(false);
                    setError("Malayalam audio playback failed.");
                };

                await audio.play();

            } catch (err) {
                setIsSpeaking(false);
                setError(
                    `Malayalam speech error: ${err.message}`
                );
            }

            return;
        }

        // Preserve existing browser speech for English.
        if (!("speechSynthesis" in window)) {
            setIsSpeaking(false);
            return;
        }

        const utterance = new SpeechSynthesisUtterance(text);

        utterance.lang = "en-IN";
        utterance.rate = 0.9;

        utterance.onstart = () => setIsSpeaking(true);
        utterance.onend = () => setIsSpeaking(false);
        utterance.onerror = () => setIsSpeaking(false);

        speechRef.current = utterance;
        window.speechSynthesis.speak(utterance);
    }


    function stopListening() {
        if (recognitionRef.current) {
            const recognition = recognitionRef.current;
            recognitionRef.current = null;
            recognition.stop();
        }

        setIsListening(false);
        setInterimTranscript("");
    }

    function startListening() {
        if (audioRef.current) {
            audioRef.current.pause();
            audioRef.current = null;
            setIsSpeaking(false);
        }
        const SpeechRecognition =
            window.SpeechRecognition ||
            window.webkitSpeechRecognition;

        if (!SpeechRecognition) {
            setError(
                isMalayalam
                    ? "ഈ ബ്രൗസറിൽ ശബ്ദ തിരിച്ചറിയൽ ലഭ്യമല്ല. Google Chrome ഉപയോഗിക്കുക."
                    : "Speech recognition is unavailable. Please use Google Chrome."
            );
            return;
        }

        if (recognitionRef.current || busy || isSpeaking) return;

        setError("");

        const recognition = new SpeechRecognition();

        recognition.lang = isMalayalam ? "ml-IN" : "en-IN";
        recognition.continuous = true;
        recognition.interimResults = true;

        recognition.onresult = (event) => {
            let finalText = "";
            let interimText = "";

            for (
                let i = event.resultIndex;
                i < event.results.length;
                i++
            ) {
                const text = event.results[i][0].transcript;

                if (event.results[i].isFinal) {
                    finalText += text + " ";
                } else {
                    interimText += text;
                }
            }

            if (finalText.trim()) {
                finalTranscriptRef.current = [
                    finalTranscriptRef.current,
                    finalText.trim(),
                ].filter(Boolean).join(" ");

                setTranscript(finalTranscriptRef.current);
            }

            setInterimTranscript(interimText.trim());
        };

        recognition.onerror = (event) => {
            if (event.error !== "no-speech" && event.error !== "aborted") {
                setError(
                    isMalayalam
                        ? `ശബ്ദ തിരിച്ചറിയൽ പിശക്: ${event.error}`
                        : `Speech recognition error: ${event.error}`
                );
            }

            setIsListening(false);
            recognitionRef.current = null;
        };

        recognition.onend = () => {
            setIsListening(false);

            if (recognitionRef.current === recognition) {
                recognitionRef.current = null;
            }
        };

        recognitionRef.current = recognition;

        try {
            recognition.start();
            setIsListening(true);
        } catch (err) {
            setError(err.message);
            recognitionRef.current = null;
            setIsListening(false);
        }
    }

    function saveCurrentAnswer() {
        stopListening();

        const value = transcript.trim();

        if (!value && currentQuestion.required) {
            setError(
                isMalayalam
                    ? "ദയവായി ഈ ചോദ്യത്തിനുള്ള ഉത്തരം നൽകുക."
                    : "Please provide an answer to this question."
            );
            return;
        }

        const updatedAnswers = {
            ...answersRef.current,
            [currentQuestion.key]: value || (
                isMalayalam ? "അറിയില്ല / നൽകിയിട്ടില്ല" : "Not provided"
            ),
        };

        answersRef.current = updatedAnswers;
        setAnswers(updatedAnswers);
        setError("");

        if (currentStep < questions.length - 1) {
            const nextStep = currentStep + 1;
            setCurrentStep(nextStep);
            setTranscript("");
            finalTranscriptRef.current = "";

            speakQuestion(questions[nextStep].prompt);
        } else {
            setCollectionComplete(true);
        }
    }

    function goBack() {
        if (currentStep === 0 || busy) return;

        stopListening();

        const previousStep = currentStep - 1;
        const previousAnswer = answersRef.current[
            questions[previousStep].key
        ];

        setCurrentStep(previousStep);
        setTranscript(
            previousAnswer === "Not provided" ||
            previousAnswer === "അറിയില്ല / നൽകിയിട്ടില്ല"
                ? ""
                : previousAnswer || ""
        );

        finalTranscriptRef.current = (
            previousAnswer === "Not provided" ||
            previousAnswer === "അറിയില്ല / നൽകിയിട്ടില്ല"
                ? ""
                : previousAnswer || ""
        );

        setCollectionComplete(false);
        setError("");
        speakQuestion(questions[previousStep].prompt);
    }

    function editCurrentAnswer(value) {
        setTranscript(value);
        finalTranscriptRef.current = value;
    }

    function buildGrievanceDetails() {
        return questions.map((question) => {
            const value = answersRef.current[question.key];

            return `${question.title}: ${value || "Not provided"}`;
        }).join("\n");
    }

    async function handleGenerateLetter() {
        if (busy || !collectionComplete) return;

        setBusy(true);
        setError("");

        try {
            const details = buildGrievanceDetails();

            const result = await generateVoiceLetter(
                details,
                language,
                letterGenerated ? letter : ""
            );

            setLetter(result.letter || "");
            setLetterGenerated(true);
        } catch (err) {
            setError(err.message);
        } finally {
            setBusy(false);
        }
    }

    async function handleSubmit() {
        if (!letter.trim() || busy || !letterGenerated) return;

        stopListening();
        setBusy(true);
        setError("");

        try {
            const result = await submitVoiceGrievance(
                letter.trim(),
                language
            );

            onResult(result);
        } catch (err) {
            setError(err.message);
        } finally {
            setBusy(false);
        }
    }

    function handleClear() {
        stopListening();

        if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
        }
        if (audioRef.current) {
            audioRef.current.pause();
            audioRef.current = null;
        }
        setIsSpeaking(false);

        setAnswers({});
        answersRef.current = {};
        setCurrentStep(0);
        setTranscript("");
        finalTranscriptRef.current = "";
        setInterimTranscript("");
        setLetter("");
        setLetterGenerated(false);
        setCollectionComplete(false);
        setError("");

        onClear?.();
    }

    return (
        <div className="space-y-5">

            {/* Heading */}
            <div>
                <h2 className="text-xl font-semibold text-gray-800">
                    {isMalayalam
                        ? "ശബ്ദം ഉപയോഗിച്ച് പരാതി കത്ത് തയ്യാറാക്കുക"
                        : "Write Grievance Letter Using Voice"}
                </h2>

                <p className="mt-1 text-sm text-gray-500">
                    {isMalayalam
                        ? "നിങ്ങളുടെ വിവരങ്ങൾ ഒന്നൊന്നായി ശബ്ദത്തിലൂടെ നൽകുക."
                        : "Provide your information through voice, one question at a time."}
                </p>
            </div>

            {/* Important Notice */}
            <div className="rounded-xl border-2 border-amber-400 bg-amber-50 p-4 shadow-sm">
                <h3 className="mb-3 font-bold text-amber-900">
                    ⚠️ {isMalayalam
                        ? "പ്രധാന അറിയിപ്പ് – ആവശ്യമായ വിവരങ്ങൾ"
                        : "IMPORTANT NOTICE – Required Information"}
                </h3>

                <p className="mb-3 text-sm text-gray-800">
                    {isMalayalam
                        ? "പരാതി കത്ത് തയ്യാറാക്കാൻ നിങ്ങളുടെ പേര്, പൂർണ്ണ വിലാസം, പരാതി ഉണ്ടായ സ്ഥലം, പ്രശ്നത്തിന്റെ വിശദാംശങ്ങൾ, കാലയളവ് എന്നിവ നൽകുക."
                        : "To prepare your grievance letter, provide your name, complete address, complaint location, issue details and duration."}
                </p>

                <p className="text-xs font-medium text-amber-900">
                    {isMalayalam
                        ? "അറിയാത്ത വിവരങ്ങൾ ഊഹിച്ച് പറയരുത്."
                        : "Do not guess information you do not know."}
                </p>
            </div>

            {/* Conversational Question Collection */}
            {!collectionComplete && (
                <div className="space-y-4 rounded-xl border border-gray-200 bg-gray-50 p-4">

                    <div className="flex items-center justify-between">
                        <h3 className="font-semibold text-gray-800">
                            {isMalayalam
                                ? "വിവരങ്ങൾ ശേഖരിക്കുന്നു"
                                : "Information Collection"}
                        </h3>

                        <span className="text-sm font-medium text-blue-700">
                            {currentStep + 1} / {questions.length}
                        </span>
                    </div>

                    {/* Progress */}
                    <div className="h-2 overflow-hidden rounded-full bg-gray-200">
                        <div
                            className="h-full rounded-full bg-blue-600 transition-all"
                            style={{
                                width: `${((currentStep + 1) / questions.length) * 100}%`,
                            }}
                        />
                    </div>

                    {/* Question */}
                    <div className="rounded-xl border border-blue-200 bg-white p-4">
                        <p className="mb-2 text-xs font-semibold uppercase text-blue-600">
                            {isMalayalam ? "ചോദ്യം" : "QUESTION"} {currentStep + 1}
                        </p>

                        <h4 className="text-lg font-semibold text-gray-800">
                            {currentQuestion.title}
                        </h4>

                        <p className="mt-2 text-sm leading-6 text-gray-700">
                            {currentQuestion.prompt}
                        </p>

                        <button
                            type="button"
                            onClick={() => speakQuestion(currentQuestion.prompt)}
                            disabled={busy || isListening}
                            className="mt-3 rounded-lg border border-blue-300 px-3 py-2 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:opacity-50"
                        >
                            🔊 {isMalayalam ? "ചോദ്യം വീണ്ടും കേൾക്കുക" : "Repeat Question"}
                        </button>
                    </div>

                    {/* Microphone */}
                    <div className="flex flex-wrap gap-3">
                        {!isListening ? (
                            <button
                                type="button"
                                onClick={startListening}
                                disabled={busy || isSpeaking}
                                className="rounded-xl bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:bg-gray-300"
                            >
                                🎤 {isMalayalam ? "സംസാരിക്കുക" : "Start Speaking"}
                            </button>
                        ) : (
                            <button
                                type="button"
                                onClick={stopListening}
                                className="rounded-xl bg-red-600 px-5 py-3 font-medium text-white"
                            >
                                ⏸ {isMalayalam ? "നിർത്തുക" : "Pause Speaking"}
                            </button>
                        )}

                        <button
                            type="button"
                            onClick={handleClear}
                            disabled={busy}
                            className="rounded-xl border border-gray-300 bg-white px-5 py-3 font-medium text-gray-700"
                        >
                            {isMalayalam ? "മായ്ക്കുക" : "Clear"}
                        </button>
                    </div>

                    {isSpeaking && (
                        <p className="text-sm font-medium text-blue-700">
                            🔊 {isMalayalam
                                ? "ചോദ്യം വായിക്കുന്നു..."
                                : "Speaking the question..."}
                        </p>
                    )}

                    {isListening && (
                        <p className="text-sm font-medium text-red-600">
                            ● {isMalayalam
                                ? "നിങ്ങളുടെ ശബ്ദം കേൾക്കുന്നു..."
                                : "Listening to your speech..."}
                        </p>
                    )}

                    {/* Recognized Answer */}
                    <div>
                        <label className="mb-2 block text-sm font-semibold text-gray-700">
                            {isMalayalam ? "നിങ്ങളുടെ ഉത്തരം" : "Your Answer"}
                        </label>

                        <textarea
                            rows={4}
                            value={transcript}
                            onChange={(event) =>
                                editCurrentAnswer(event.target.value)
                            }
                            placeholder={
                                isMalayalam
                                    ? "നിങ്ങളുടെ ഉത്തരം ഇവിടെ കാണിക്കും..."
                                    : "Your recognized answer will appear here..."
                            }
                            className="w-full rounded-xl border border-gray-300 bg-white p-3 text-gray-800 focus:border-blue-500 focus:outline-none"
                        />

                        {interimTranscript && (
                            <p className="mt-2 text-sm text-blue-600">
                                {isMalayalam ? "തിരിച്ചറിയുന്നു:" : "Listening:"}{" "}
                                {interimTranscript}
                            </p>
                        )}
                    </div>

                    {/* Navigation */}
                    <div className="flex flex-wrap gap-3">
                        {currentStep > 0 && (
                            <button
                                type="button"
                                onClick={goBack}
                                disabled={busy || isListening}
                                className="rounded-xl border border-gray-300 bg-white px-5 py-3 font-medium text-gray-700"
                            >
                                {isMalayalam ? "മുമ്പത്തെ ചോദ്യം" : "Previous"}
                            </button>
                        )}

                        <button
                            type="button"
                            onClick={saveCurrentAnswer}
                            disabled={busy || isListening}
                            className="flex-1 rounded-xl bg-indigo-600 px-5 py-3 font-semibold text-white hover:bg-indigo-700 disabled:bg-gray-300"
                        >
                            {currentStep === questions.length - 1
                                ? isMalayalam
                                    ? "വിവരങ്ങൾ പൂർത്തിയാക്കുക"
                                    : "Complete Information"
                                : isMalayalam
                                    ? "അടുത്ത ചോദ്യം"
                                    : "Save Answer & Continue"}
                        </button>
                    </div>
                </div>
            )}

            {/* Completed Collection */}
            {collectionComplete && !letterGenerated && (
                <div className="space-y-4 rounded-xl border border-green-200 bg-green-50 p-4">
                    <h3 className="font-semibold text-green-800">
                        ✓ {isMalayalam
                            ? "വിവര ശേഖരണം പൂർത്തിയായി"
                            : "Information Collection Completed"}
                    </h3>

                    <p className="text-sm text-green-800">
                        {isMalayalam
                            ? "നൽകിയ വിവരങ്ങൾ പരിശോധിച്ച് പരാതി കത്ത് തയ്യാറാക്കാം."
                            : "Your collected information is ready. You can now generate your grievance letter."}
                    </p>

                    <div className="space-y-2">
                        {questions.map((question) => (
                            <div key={question.key} className="rounded-lg bg-white p-3">
                                <p className="text-xs font-semibold text-gray-500">
                                    {question.title}
                                </p>
                                <p className="mt-1 text-sm text-gray-800">
                                    {answers[question.key] || (
                                        isMalayalam ? "നൽകിയിട്ടില്ല" : "Not provided"
                                    )}
                                </p>
                            </div>
                        ))}
                    </div>

                    <button
                        type="button"
                        onClick={() => {
                            setCollectionComplete(false);
                            setCurrentStep(0);
                            setTranscript(answersRef.current.name || "");
                            finalTranscriptRef.current = answersRef.current.name || "";
                        }}
                        className="w-full rounded-xl border border-green-300 bg-white px-5 py-3 font-medium text-green-800"
                    >
                        {isMalayalam
                            ? "വിവരങ്ങൾ വീണ്ടും പരിശോധിക്കുക"
                            : "Review Information"}
                    </button>

                    <button
                        type="button"
                        onClick={handleGenerateLetter}
                        disabled={busy}
                        className="w-full rounded-xl bg-indigo-600 px-5 py-3 font-semibold text-white hover:bg-indigo-700 disabled:bg-gray-300"
                    >
                        {busy
                            ? isMalayalam
                                ? "കത്ത് തയ്യാറാക്കുന്നു..."
                                : "Generating Letter..."
                            : isMalayalam
                                ? "പരാതി കത്ത് തയ്യാറാക്കുക"
                                : "Generate Grievance Letter"}
                    </button>
                </div>
            )}

            {/* Generated Editable Letter */}
            {letterGenerated && (
                <div className="space-y-4 rounded-xl border border-green-200 bg-green-50 p-4">
                    <h3 className="font-semibold text-green-800">
                        {isMalayalam
                            ? "തയ്യാറാക്കിയ പരാതി കത്ത്"
                            : "Generated Grievance Letter"}
                    </h3>

                    <p className="text-xs text-green-700">
                        {isMalayalam
                            ? "സമർപ്പിക്കുന്നതിന് മുമ്പ് കത്ത് പരിശോധിച്ച് തിരുത്തുക."
                            : "Review and edit the letter before submitting it."}
                    </p>

                    <textarea
                        rows={18}
                        value={letter}
                        onChange={(event) => setLetter(event.target.value)}
                        className="w-full rounded-xl border border-gray-300 bg-white p-4 text-sm leading-7 text-gray-800 focus:border-blue-500 focus:outline-none"
                    />

                    <button
                        type="button"
                        onClick={handleSubmit}
                        disabled={!letter.trim() || busy}
                        className="w-full rounded-xl bg-green-600 px-5 py-3 font-semibold text-white hover:bg-green-700 disabled:bg-gray-300"
                    >
                        {busy
                            ? isMalayalam
                                ? "പരാതി സമർപ്പിക്കുന്നു..."
                                : "Submitting Grievance..."
                            : isMalayalam
                                ? "പരാതി സമർപ്പിക്കുക"
                                : "Submit Grievance"}
                    </button>
                </div>
            )}

            {/* Processing */}
            {busy && (
                <div className="rounded-lg bg-blue-50 p-3 text-sm text-blue-700">
                    {isMalayalam
                        ? "ദയവായി കാത്തിരിക്കുക. AI നിങ്ങളുടെ പരാതി പ്രോസസ്സ് ചെയ്യുന്നു."
                        : "Please wait. AI is processing your grievance."}
                </div>
            )}

            {/* Error */}
            {error && (
                <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                    {error}
                </div>
            )}
        </div>
    );
}
