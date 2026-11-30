from typing import Dict

# Explicit capability matrix for the neonize (whatsmeow multi-device) integration.
# Every feature in the UI checks this matrix so unsupported operations are never faked.
CAPABILITIES: Dict[str, dict] = {
    "qr_login": {"supported": True, "notes": "Genuine WhatsApp multi-device QR linking"},
    "session_persistence": {"supported": True, "notes": "Persistent SQLite whatsmeow device store"},
    "text_send_receive": {"supported": True, "notes": "Real-time E2EE text messaging"},
    "message_reply": {"supported": True, "notes": "Quoted replies via contextInfo"},
    "message_edit": {"supported": True, "notes": "Edit sent messages within WhatsApp time window"},
    "message_delete": {"supported": True, "notes": "Revoke/delete sent messages for everyone"},
    "message_react": {"supported": True, "notes": "Emoji reactions on messages"},
    "message_forward": {"supported": True, "notes": "Forward text or media messages to other chats"},
    "media_send_receive": {"supported": True, "notes": "Images, videos, documents, audio, and voice notes"},
    "contacts": {"supported": True, "notes": "Contact list, profile pictures, user info, block/unblock"},
    "groups": {"supported": True, "notes": "Group chats, metadata, participants, invite links, topic/name"},
    "chat_pin_archive_mute": {"supported": True, "notes": "App-state sync or local state + WhatsApp sync"},
    "typing_presence": {"supported": True, "notes": "Real-time typing/recording indicators"},
    "privacy_settings": {"supported": True, "notes": "Read/update WhatsApp privacy settings"},
    "profile_editing": {"supported": True, "notes": "Update display name and status message"},
    "voice_calls": {
        "supported": False,
        "notes": "WhatsApp Web multi-device protocol (whatsmeow) does not support placing/answering WebRTC voice calls; incoming call offers can be observed or rejected.",
    },
    "video_calls": {
        "supported": False,
        "notes": "WhatsApp Web multi-device protocol (whatsmeow) does not support WebRTC video calls.",
    },
    "group_calls": {
        "supported": False,
        "notes": "Group voice/video calls are not supported by whatsmeow.",
    },
    "status_posting": {
        "supported": False,
        "notes": "Status/Stories posting and viewing are not exposed reliably in this client.",
    },
    "communities": {
        "supported": False,
        "notes": "Full Communities management is limited in whatsmeow; linked sub-groups appear as standard groups.",
    },
}
