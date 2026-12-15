"""Synthetic, seedable pages for FakeConnector; no network or real member data."""
from html import escape
from .formularios_empleo import FormPage, Question


def pages():
    return [FormPage([Question('phone','Mobile phone number','text',prefilled='5550100')],title='Contact info'),
            FormPage([Question('resume','Resume*','radio',['cv-ejemplo.pdf','cv-otro.pdf'],True,'cv-otro.pdf')],title='Resume*'),
            FormPage([Question('follow','Sigue a Empresa Ejemplo','checkbox',prefilled=True)],title='Revisa tu solicitud')]


def render(session):
    index=session['index'];page=session['pages'][index];out=[]
    out.append(f'<section><button aria-label="Descartar">×</button><p componentkey="sduiA11y_screenStart">{index+1}/{len(session["pages"])} páginas</p>')
    out.append(f'<div data-testid="lazy-column"><p>{escape(page.title)}</p>')
    if index==len(session['pages'])-1:
        out.append('<dl>')
        for old in session['pages'][:-1]:
            for q in old.questions:
                if q.kind=='file':continue
                value='true' if q.prefilled is True else 'false' if q.prefilled is False else str(q.prefilled or '')
                out.append(f'<dt>{escape(q.text)}</dt><dd>{escape(value)}</dd>')
        out.append('</dl>')
    for q in page.questions:
        key=escape(q.id,quote=True);label=escape(q.text);value=escape(str(q.prefilled or ''),quote=True)
        if q.kind=='radio':
            out.append(f'<fieldset id="{key}"><legend>{label}</legend>')
            for n,option in enumerate(q.options):
                out.append(f'<input id="{key}-{n}" type="radio" name="{key}" aria-label="{escape(option,quote=True)}" '+('checked' if q.prefilled==option else '')+'>')
            out.append('</fieldset>')
        elif q.kind=='select':
            out.append(f'<label for="{key}">{label}</label><select id="{key}">')
            for n,option in enumerate(q.options):out.append(f'<option value="{n}" '+('selected' if q.prefilled==option else '')+f'>{escape(option)}</option>')
            out.append('</select>')
        else:
            checked=' checked' if q.kind=='checkbox' and q.prefilled else ''
            out.append(f'<label for="{key}">{label}</label><input id="{key}" type="{q.kind}" value="{value}"{checked}>')
    out.append('</div><footer>')
    if 0<index<len(session['pages'])-1:out.append('<button>Volver</button>')  # observed: the review page has no «Volver»
    out.append('<button>'+('Enviar solicitud' if index==len(session['pages'])-1 else 'Revisar' if index==len(session['pages'])-2 else 'Siguiente')+'</button></footer></section>')
    return ''.join(out)
