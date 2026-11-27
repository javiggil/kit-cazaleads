#!/usr/bin/env python3
"""Banco sintetico anonimizado: 50 pares etiquetados (30 misma entidad, 20 distinta). Todo inventado.
Telefonos 976 55x xxx y dominios .example: ficticios. Coordenadas: rejilla alrededor del centro de Zaragoza."""
import sys, json, datetime
sys.path.insert(0, '.')
from itertools import combinations
import fusion_engine as fe

_n = [0]
def R(src, name, address=None, cp=None, ll=None, phone=None, web=None, cif=None, cat=None, email=None, status=None,
      fetched='2026-10-15', method=None, verif=None, decisor=None):
    _n[0] += 1
    return dict(source=src, src_id='%s-%03d' % (src, _n[0]), name=name, address=address, cp=cp,
                lat=ll[0] if ll else None, lon=ll[1] if ll else None, phone=phone, web=web, cif=cif, cat=cat,
                email=email, status=status, fetched=fetched, method=method or ('api' if src in ('osm', 'maps') else 'scrape_estructurado'),
                verif=verif or {}, decisor=decisor)

Z = (41.6500, -0.8800)      # origen; 0.001 lat = 111 m, 0.001 lon = 83 m
def at(dn_m=0, de_m=0):
    return (round(Z[0] + dn_m / 111000, 6), round(Z[1] + de_m / 83000, 6))

# (etiqueta 1=misma / 0=distinta, registro A, registro B, nota)
PAIRS = [
 # ---------------- misma entidad (30)
 (1, R('osm', 'Horno San Valero', 'Calle Mayor 14', '50001', at(0, 0), cat='panaderia'),
     R('directorio', 'Panadería Horno S. Valero', 'C/ Mayor, 14', '50001', None, '976 55 50 01', cat='panaderia'), 'abreviatura santo + sin coords'),
 (1, R('directorio', 'Talleres Mecánicos López, S.L.', 'Avda. Navarra 45', '50010', None, '976 555 012'),
     R('maps', 'Talleres Lopez', 'Avenida de Navarra, 45', '50010', at(900, 400), '+34976555012'), 'forma juridica + telefono formatos'),
 (1, R('borme', 'CLINICA DENTAL SONRISA SLP', 'CALLE CONDE ARANDA 8', '50003', None, cif='B12345674'),
     R('web', 'Clínica Dental Sonrisa', 'C/ Conde de Aranda, nº 8, 1º', '50003', None, cif='B12345674', web='https://www.clinicasonrisa.example/'), 'CIF igual'),
 (1, R('osm', 'Peluquería Mª Carmen', 'Calle Delicias 33', '50009', at(300, -500)),
     R('maps', 'Peluqueria Maria Carmen', None, '50009', at(320, -520)), 'Mª = Maria, 30 m'),
 (1, R('maps', 'Bar El Rincón de Pepe', 'Calle Alfonso I 21', '50003', at(-200, 100), cat='bar'),
     R('directorio', 'El Rincon De Pepe Bar', 'C/ Alfonso I, 21', '50003', None, cat='bar'), 'orden de tokens'),
 (1, R('web', 'Ferretería Industrial Arga', 'Av. Alcalde Caballero 23', '50014', None, web='arga-ferreteria.example'),
     R('borme', 'FERRETERIA INDUSTRIAL ARGA SL', 'AVDA. ALCALDE CABALLERO 23', '50014', None), 'web vs BORME solo nombre+direccion'),
 (1, R('maps', 'Gestoría Pilar R.', 'Calle Coso 60', '50004', at(50, 50), '976 555 040'),
     R('directorio', 'Asesoramientos y Servicios del Ebro S.L.', 'Calle Coso 60', '50004', None, '976555040'), 'nombre comercial vs razon social: solo tel+dir'),
 (1, R('osm', 'Cafetería Luna Plena', None, '50005', at(700, 300), web='https://www.cafeteria-lunaplena.example/?utm_source=google'),
     R('directorio', 'Cafeteria Luna Plena', None, '50005', at(780, 310), web='cafeteria-lunaplena.example'), 'dominio con utm, 90 m'),
 (1, R('maps', 'Floristería Las Delicias', 'Calle Delicias 10', '50009', at(310, -480), '(+34) 976 55 50 33'),
     R('directorio', 'Floristeria Delicias', 'C/ Delicias 10', '50009', None, '0034976555033'), 'prefijos de telefono'),
 (1, R('maps', 'Academia Idiomas Atlántico', 'Calle San Miguel 5', '50001', at(100, -60), cat='academia'),
     R('osm', 'Atlántico Academia de Idiomas', None, '50001', at(120, -30), cat='academia'), 'tokens reordenados'),
 (1, R('borme', 'REFORMAS INTEGRALES BEIRA, S.L.U.', 'CL GRAN VIA 40', '50005', None, cif='B50112234'),
     R('web', 'Reformas Beira', None, None, None, cif='B50112234', web='reformasbeira.example'), 'solo CIF + nombre'),
 (1, R('directorio', 'Carnicería Hermanos Gómez', 'Calle Predicadores 7', '50003', None, cat='carniceria'),
     R('maps', 'Carniceria Hnos. Gomez', 'Calle Predicadores 7', '50003', at(600, 150), cat='carniceria'), 'Hnos'),
 (1, R('osm', 'Restaurante La Parra', 'Calle Cinco de Marzo 9', '50004', at(-300, 250), cat='restaurante'),
     R('maps', 'La Parra Restaurante', 'Calle 5 de Marzo, 9', '50004', at(-290, 260), cat='restaurante'), 'numero en letra/cifra no afecta'),
 (1, R('directorio', 'Taller Chapa y Pintura Ebro C.B.', 'Pol. Ind. Cogullada, nave 4', '50014', None, '+34 650 55 50 70'),
     R('maps', 'Chapa y Pintura Ebro', 'Poligono Cogullada nave 4', '50014', at(1500, 900), '650555070'), 'movil igual, 60 m'),
 (1, R('maps', 'Librería Pasaje', 'Paseo Independencia 12', '50004', at(250, 120)),
     R('directorio', 'LIBRERIA EL PASAJE', 'Pº Independencia, 12', '50004', None), 'articulo extra'),
 (1, R('osm', 'Farmacia Lda. Ruiz', 'Calle Mayor 3', '50001', at(30, -10), cat='farmacia'),
     R('maps', 'Farmacia Ruiz', 'Calle Mayor 3', '50001', at(40, -20), cat='farmacia'), 'Lda. extra'),
 (1, R('web', 'Estudio Arquitectura Moreno y Asociados', 'Calle Costa 11', '50001', None, web='morenoasociados.example'),
     R('borme', 'MORENO Y ASOCIADOS ARQUITECTOS SLP', 'CALLE COSTA 11', '50001', None), 'orden/palabras distintas'),
 (1, R('maps', 'Pastelería Dulce Aragón', 'Calle Heroísmo 4', '50003', at(-500, 700), '976 555 091'),
     R('directorio', 'Pasteleria Dulce Aragon', 'C/ Heroismo 4', '50003', at(-500, 700), '612 555 092'), 'dos telefonos del mismo negocio'),
 (1, R('osm', 'Bar Los Arcos', None, '50006', at(520, 600)),
     R('maps', 'Bar Los Arcos', None, '50006', at(530, 610)), 'facil'),
 (1, R('directorio', 'Clínica Veterinaria Huellas', None, '50007', None, '976 555 110'),
     R('web', 'Clinica Veterinaria Huellas SL', None, '50007', None, web='huellasvet.example'), 'solo nombre + cp'),
 (1, R('maps', 'Taller Hnos. Ibáñez', 'Calle Pignatelli 2', '50004', at(200, -300)),
     R('osm', 'Talleres Ibañez Hermanos', None, '50004', at(260, -290)), 'plural + orden, 70 m'),
 (1, R('directorio', 'Peluquería Canina Guau', 'Calle Moncasi 8', '50006', None, '976 555 120'),
     R('maps', 'Guau Peluquería Canina', 'Calle Moncasi 8', '50006', at(400, 800), '+34 976 555 120'), 'telefono igual'),
 (1, R('maps', 'Informática Cierzo', 'Calle Boggiero 15', '50003', at(180, 500), '976 555 130', web='cierzoinformatica.example'),
     R('directorio', 'Cierzo Informática S.L.', 'Calle Boggiero 15', '50003', at(330, 480), '976555130', web='http://www.cierzoinformatica.example/'), 'geocodificado a 150+ m'),
 (1, R('directorio', 'Óptica Visión Clara', 'Calle Antiguo 3', '50001', at(0, 0), '976 555 140', web='opticavisionclara.example'),
     R('maps', 'Óptica Visión Clara', 'Avenida Goya 70', '50006', at(650, 400), '976555140', web='opticavisionclara.example'), 'se mudo: direccion vieja'),
 (1, R('borme', 'MESON DEL CIERZO SOCIEDAD LIMITADA.', 'C/ ALFONSO I, 21', '50003', None),
     R('maps', 'Mesón del Cierzo', 'Calle Alfonso I 21', '50003', at(-190, 90)), 'forma juridica larga'),
 (1, R('osm', 'Carpintería San José', None, '50008', at(-800, -200)),
     R('directorio', 'Carpinteria S. Jose', None, '50008', at(-780, -190)), 'S. = San'),
 (1, R('directorio', 'Asesoría Fiscal Aragón', None, '50002', None, email='info@asesoriafiscal-aragon.example'),
     R('web', 'Asesoría Fiscal Aragón', None, '50002', None, web='https://asesoriafiscal-aragon.example/contacto'), 'dominio del correo'),
 (1, R('directorio', 'Fontanería Aragón 24h', None, '50010', None, '976 555 150'),
     R('maps', 'Fontaneria Aragon 24 horas', None, '50010', at(1000, 1500), '976555150'), 'telefono + cp'),
 (1, R('osm', 'Cafetería Central', 'Plaza España 2', '50001', at(-50, 30), cat='cafeteria'),
     R('directorio', 'Café Central', 'Pza. España, 2', '50001', None, cat='cafeteria'), 'cafe/cafeteria'),
 (1, R('maps', 'Bar Ebro', 'Calle Mayor 28', '50001', at(60, 5), status='CLOSED_PERMANENTLY', fetched='2026-11-10'),
     R('directorio', 'Bar Ebro', 'C/ Mayor 28', '50001', None, '976 555 160', fetched='2024-02-01'), 'cerrado en maps, vivo en directorio viejo'),
 # ---------------- distinta (20)
 (0, R('maps', 'Peluquería Ana', 'Calle Delicias 12', '50009', at(300, -490), cat='peluqueria'),
     R('maps', 'Peluquería Eva', 'Calle Delicias 14', '50009', at(320, -470), cat='peluqueria'), 'vecinos misma calle'),
 (0, R('maps', 'Bar Central', 'Calle Mayor 5', '50001', at(0, 0)),
     R('osm', 'Bar Central', 'Calle Mayor 5', '22001', (42.140, -0.408)), 'mismo nombre y calle, otra ciudad'),
 (0, R('maps', 'Panadería Don Pan', 'Calle Mayor 20', '50001', at(10, 10), '976 555 201', cat='panaderia'),
     R('maps', 'Panadería Don Pan', 'Avda. Madrid 100', '50017', at(-1500, 1100), '976 555 202', cat='panaderia'), 'cadena: otro local 1,9 km'),
 (0, R('maps', 'Supermercados Ebro', 'Calle Coso 100', '50001', at(0, 0), '976 555 210', web='supermercadosebro.example'),
     R('directorio', 'Supermercados Ebro', 'Calle Sagasta 30', '50006', at(500, 300), '976 555 211', web='supermercadosebro.example'), 'franquicia mismo dominio 600 m'),
 (0, R('directorio', 'MUEBLES DELTA SL', 'CALLE ALFONSO I 1', '50003', None, cif='B99887762'),
     R('maps', 'Muebles Delta', 'Calle Duquesa Villahermosa 5', '50009', at(-2000, -1000), cif='B99887762'), 'misma empresa, otro local (hermana)'),
 (0, R('maps', 'Seguros Aurora', 'Calle Coso 5', '50003', at(0, 0), '902 123 456'),
     R('directorio', 'Reparaciones Aurora Hogar', 'Calle Salvador Minguijón 8', '50003', at(1500, 1200), '902 123 456'), 'centralita compartida'),
 (0, R('directorio', 'Bar Pepe', 'Calle Violante de Hungría 3', '50009', None, web='https://www.facebook.com/barpepe'),
     R('directorio', 'Bar Luis', 'Calle Violante de Hungria 7', '50009', None, web='https://www.facebook.com/barluis'), 'redes distintas'),
 (0, R('maps', 'Clínica Dental Norte', 'Calle Sanclemente 9', '50001', at(100, 40), cat='dental'),
     R('maps', 'Gestoría Norte', 'Calle Sanclemente 9', '50001', at(105, 42), cat='gestoria'), 'mismo edificio, otro rubro'),
 (0, R('maps', 'Taller Ruiz', 'Calle Franco y López 4', '50005', at(900, -200), '976 555 220'),
     R('maps', 'Taller Ruiz e Hijos', 'Calle Cadiz 30', '50004', at(-300, 100), '976 555 221'), 'nombres casi iguales, 1,3 km'),
 (0, R('maps', 'Bar Ribera', 'Calle Mayor 28', '50001', at(60, 5), status='CLOSED_PERMANENTLY'),
     R('osm', 'Cervecería Nueva Era', 'Calle Mayor 28', '50001', at(62, 6), fetched='2026-11-01'), 'sucesion en el mismo local'),
 (0, R('borme', 'BAR PEPE SL', 'CALLE PIGNATELLI 12', '50004', None, cif='B44200319'),
     R('web', 'Bar Pepe SL', 'Calle Cervantes 3', '50006', at(600, 400), cif='B71509921'), 'CIF distinto'),
 (0, R('maps', 'Bar Lola', 'Calle Alfonso I 3', '50003', at(0, 0), '976 555 012'),
     R('directorio', 'Cafetería Marina', 'Calle Zurita 4', '50003', at(300, 200), '976 555 021'), 'telefonos casi iguales'),
 (0, R('directorio', 'Bar Lola', None, '50003', None, web='https://barlola.wixsite.com/inicio'),
     R('directorio', 'Bar Luna', None, '50004', None, web='https://barluna.wixsite.com/inicio'), 'misma plataforma de webs'),
 (0, R('maps', 'Casa Pepe', 'Calle Cuarte 4', '50003', at(10, 0), cat='panaderia'),
     R('maps', 'Casa Pepe', 'Calle Cuarte 6', '50003', at(40, 0), cat='zapateria'), 'mismo nombre, otro rubro'),
 (0, R('maps', 'Hostal Pilar', 'Calle Pilar 1', '50003', at(0, 0), cat='alojamiento'),
     R('maps', 'Restaurante Pilar', 'Calle Pilar 1', '50003', at(5, 5), cat='restaurante'), 'mismo local, otro rubro'),
 (0, R('maps', 'Farmacia Mayor', 'Calle Mayor 14', '50001', at(0, 0), cat='farmacia'),
     R('maps', 'Farmacia Mayor', 'Calle Mayor 14', '50300', (41.353, -1.640), cat='farmacia'), 'otra ciudad'),
 (0, R('maps', 'Pizzería Napoli Express', 'Calle Gran Vía 3', '50005', at(0, 0), '902 555 300', web='napoliexpress.example'),
     R('maps', 'Pizzería Napoli Express', 'Calle Sagasta 9', '50006', at(1100, 800), '902 555 300', web='napoliexpress.example'), 'franquicia central'),
 (0, R('maps', 'Taller Gómez', 'Calle Mayor 5', '50001', at(0, 0)),
     R('osm', 'Taller Gómez', 'Calle Mayor 5', '50800', (41.60, -1.10)), 'mismo nombre y calle, 50 km'),
 (0, R('maps', 'Óptica Sol', 'Calle Cuarte 20', '50003', at(0, 0), cat='optica'),
     R('maps', 'Óptica Soler', 'Calle Cuarte 40', '50003', at(150, 20), cat='optica'), 'nombres parecidos, 150 m'),
 (0, R('directorio', 'Bar La Plaza', None, '50001', None),
     R('maps', 'Bar La Plaza', 'Calle Los Pinos 3', '50197', at(8000, 3000)), 'mismo nombre, otro CP'),
]

def evaluate(t=(fe.T_SAME, fe.T_PROB, fe.T_DIST), verbose=False):
    rows = []
    for lab, a, b, note in PAIRS:
        for r in (a, b):
            fe.normalize(r)
        sc, why, fl, ns = fe.score_pair(a, b)
        rows.append((lab, sc, fe.decide(sc, fl, t), note, ' '.join(why), sorted(fl)))
    return rows

def metrics(rows):
    tp = sum(1 for l, s, d, *_ in rows if l == 1 and d in ('misma', 'probable'))
    fp = sum(1 for l, s, d, *_ in rows if l == 0 and d in ('misma', 'probable'))
    fn = sum(1 for l, s, d, *_ in rows if l == 1 and d in ('distinta',))
    dud_p = sum(1 for l, s, d, *_ in rows if l == 1 and d == 'dudosa')
    dud_n = sum(1 for l, s, d, *_ in rows if l == 0 and d == 'dudosa')
    pos = sum(1 for r in rows if r[0] == 1)
    prec = tp / (tp + fp) if tp + fp else 1.0
    rec = tp / pos
    auto = sum(1 for l, s, d, *_ in rows if d in ('misma', 'distinta'))
    return dict(tp=tp, fp=fp, fn=fn, dudosa_pos=dud_p, dudosa_neg=dud_n, precision=round(prec, 3), recall=round(rec, 3),
                recall_si_dudosas_se_revisan=round((tp + dud_p) / pos, 3), pares_automaticos=auto, total=len(rows))

def full_pipeline():
    recs = []
    gold = {}
    for i, (lab, a, b, note) in enumerate(PAIRS):
        for r in (a, b):
            recs.append(r)
        if lab == 1:
            gold[len(recs) - 2] = gold[len(recs) - 1] = i
        else:
            gold[len(recs) - 2] = 1000 + 2 * i
            gold[len(recs) - 1] = 1001 + 2 * i
    res = fe.resolve(recs)
    pred = {}
    for ci, m in enumerate(res['clusters']):
        for x in m:
            pred[x] = ci
    allp = list(combinations(range(len(recs)), 2))
    tp = sum(1 for a, b in allp if gold[a] == gold[b] and pred[a] == pred[b])
    fp = sum(1 for a, b in allp if gold[a] != gold[b] and pred[a] == pred[b])
    fn = sum(1 for a, b in allp if gold[a] == gold[b] and pred[a] != pred[b])
    true_pairs = {(a, b) for a, b in allp if gold[a] == gold[b]}
    blk_rec = len(true_pairs & res['pairs']) / len(true_pairs)
    return recs, res, dict(registros=len(recs), pares_posibles=len(allp), pares_candidatos=len(res['pairs']),
                           reduccion=round(1 - len(res['pairs']) / len(allp), 4), recall_bloqueo=round(blk_rec, 3),
                           tp=tp, fp=fp, fn=fn, precision=round(tp / (tp + fp), 3) if tp + fp else 1,
                           recall=round(tp / (tp + fn), 3), fichas=len(res['fichas']), dudosas=len(res['dudosas']))

if __name__ == '__main__':
    rows = evaluate()
    print(json.dumps(metrics(rows), ensure_ascii=False))
    for i, (l, s, d, note, why, fl) in enumerate(rows, 1):
        ok = (l == 1 and d in ('misma', 'probable')) or (l == 0 and d in ('distinta',))
        print('%2d %s lab=%d %-8s %6.1f %-34s %s %s' % (i, 'OK ' if ok else '!! ', l, d, s, note[:34], ','.join(fl), '' if ok else why))
    recs, res, m = full_pipeline()
    print(json.dumps(m, ensure_ascii=False))
    print('bloques gigantes:', res['big_blocks'], 'rechazos:', len(res['rejected']))
