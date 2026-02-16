import streamlit as st
import google.generativeai as genai
import json
import os
import io
from gtts import gTTS
from docx import Document

# --- 1. CONFIGURAÇÕES TÉCNICAS E DE INTERFACE ---
st.set_page_config(page_title="Assistente Judicial", page_icon="⚖️", layout="wide")

DB_FILE = "juris_data.json"

# Inicialização de variáveis de estado
if "mensagens" not in st.session_state: st.session_state.mensagens = []
if "caso_ativo" not in st.session_state: st.session_state.caso_ativo = None
if "audio_processado" not in st.session_state: st.session_state.audio_processado = False

# --- 2. MOTOR DE PERSISTÊNCIA (JSON) ---
def carregar_banco():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f: return json.load(f)
        except: return {}
    return {}

def guardar_banco(dados):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=4)

# --- 3. BARRA LATERAL (GESTÃO E CONFIGURAÇÕES) ---
with st.sidebar:
    st.title("⚖️ Assistente Judicial")
    st.subheader("Configurações de Acesso")
    # ATENÇÃO: Coloca a tua chave aqui através da interface do site, não no código!
    api_key= st.secrets["GOOGLE_API_KEY"]
    
    st.divider()
    st.subheader("📂 Gestão de Processos")
    
    banco = carregar_banco()
    lista_casos = list(banco.keys())
    
    # Criar novo caso
    nome_novo = st.text_input("Nome do novo processo:")
    if st.button("➕ Criar/Abrir Processo"):
        if nome_novo:
            st.session_state.caso_ativo = nome_novo
            st.session_state.mensagens = banco.get(nome_novo, [])
            if nome_novo not in banco:
                banco[nome_novo] = []
                guardar_banco(banco)
            st.session_state.audio_processado = False # Reset
            st.rerun()

    # Selecionar existente
    if lista_casos:
        caso_sel = st.selectbox("Carregar processo salvo:", lista_casos)
        if st.button("📁 Carregar"):
            st.session_state.caso_ativo = caso_sel
            st.session_state.mensagens = banco.get(caso_sel, [])
            st.session_state.audio_processado = False # Reset
            st.rerun()

    st.divider()
    modo_voz = st.toggle("🎙️ IA Responde por Voz", value=True)
    
    if st.session_state.mensagens:
        if st.button("📄 Exportar Relatório Word"):
            doc = Document()
            doc.add_heading(f"Relatório Jurídico: {st.session_state.caso_ativo}", 0)
            for m in st.session_state.mensagens:
                p = doc.add_paragraph()
                p.add_run(f"{'JURISTA (IA)' if m['role']=='model' else 'FACTOS (CLIENTE)'}: ").bold = True
                p.add_run(m['content'])
            
            target = io.BytesIO()
            doc.save(target)
            st.download_button("⬇️ Baixar Ficheiro DOCX", target.getvalue(), f"{st.session_state.caso_ativo}.docx")

# --- 4. LÓGICA DE INTELIGÊNCIA ARTIFICIAL ---
def processar_ia(conteudo, eh_audio=False):
    if not api_key:
        return "Erro: Falta a API Key na barra lateral."

    genai.configure(api_key=api_key)
    # Recomendado manter 1.5-flash para garantir estabilidade no processamento de áudio atual
    model = genai.GenerativeModel(
        model_name="gemini-3-flash-preview",
        system_instruction=(
            "1. Você é um Consultor Jurídico Sénior.\n"
            "2. Responda com base na Constituição, Código Penal, Código Civil, ou legislação da região destacada pelo usuário.\n"
            "3. Seja formal e cite artigos quando possível.\n"
            "4. Se o usuário enviar um áudio, analise-o juridicamente conforme as leis de Angola.\n"
            "5. Considere a data atual para prazos legais."
        )
    )

    historico_ia = []
    for m in st.session_state.mensagens:
        role = "user" if m["role"] == "user" else "model"
        content = m["content"] if not m["content"].startswith("🎤") else "O usuário enviou uma descrição via áudio."
        historico_ia.append({"role": role, "parts": [content]})

    try:
        chat = model.start_chat(history=historico_ia)
        if eh_audio:
            # Envia o áudio diretamente na conversa para manter o histórico
            response = chat.send_message([
                {"mime_type": "audio/wav", "data": conteudo},
                "Analise os factos deste áudio segundo as leis de Angola."
            ])
        else:
            response = chat.send_message(conteudo)
        
        return response.text
    except Exception as e:
        return f"Erro ao processar na API da Google: {str(e)}"

# --- 5. INTERFACE DE CHAT E ENTRADA ---
if st.session_state.caso_ativo:
    st.title(f"💼 Processo: {st.session_state.caso_ativo}")

    # Mostrar histórico
    for m in st.session_state.mensagens:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

    # --- ZONA DE ENTRADA NATIVA DO STREAMLIT ---
    st.write("---")
    col_texto, col_audio = st.columns([3, 1])
    
    prompt_txt = st.chat_input("Descreva os factos em texto...")
    
    # Gravador nativo do Streamlit (nunca falha a importação)
    audio_data = st.audio_input("🎙️ Gravar Voz")

    conteudo_enviar = None
    eh_audio = False
    msg_display = ""

    # Prevenir que o mesmo áudio seja processado duas vezes no rerun
    if audio_data and not st.session_state.audio_processado:
        conteudo_enviar = audio_data.getvalue()
        eh_audio = True
        msg_display = "🎤 [Áudio Registado e Enviado]"
        st.session_state.audio_processado = True # Marca como lido
    elif prompt_txt:
        conteudo_enviar = prompt_txt
        msg_display = prompt_txt
        st.session_state.audio_processado = False # Prepara para o próximo áudio

    # Lógica de resposta
    if conteudo_enviar:
        # 1. Adicionar pergunta
        st.session_state.mensagens.append({"role": "user", "content": msg_display})
        with st.chat_message("user"):
            st.markdown(msg_display)

        # 2. Resposta IA
        with st.chat_message("model"):
            with st.spinner("⚖️ A analisar caso e legislação..."):
                res_text = processar_ia(conteudo_enviar, eh_audio=eh_audio)
                st.markdown(res_text)
                st.session_state.mensagens.append({"role": "model", "content": res_text})
                
                # 3. Gerar áudio (se ativado)
                if modo_voz and not res_text.startswith("Erro"):
                    try:
                        tts = gTTS(text=res_text[:600], lang='pt')
                        audio_fp = io.BytesIO()
                        tts.write_to_fp(audio_fp)
                        st.audio(audio_fp.getvalue(), format="audio/mp3", autoplay=True)
                    except:
                        st.warning("Não foi possível gerar a voz neste momento.")

        # 4. Guardar
        banco[st.session_state.caso_ativo] = st.session_state.mensagens
        guardar_banco(banco)
        st.rerun() # Atualiza a tela para mostrar tudo limpo

else:
    st.info("👋 Bem-vindo! Comece por criar um processo na barra lateral.")

# --- CORREÇÃO DO CSS ---
st.markdown("""
    <style>
    .stChatFloatingInputContainer { background-color: rgba(0,0,0,0.05); }
    .stChatMessage { border-radius: 15px; margin-bottom: 10px; }
    </style>
    """, unsafe_allow_html=True) # ✅ Erro corrigido aqui!