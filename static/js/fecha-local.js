/*
 * Fecha "AAAA-MM-DD" con la hora del equipo de la panadería.
 * No usar fecha.toISOString().split('T')[0]: toISOString() trabaja en hora
 * UTC y en Colombia, desde las 7 p. m., devuelve el día siguiente.
 * Sin argumento devuelve la fecha de hoy.
 */
function fechaLocalISO(fecha) {
    const f = fecha || new Date();
    const dos = n => String(n).padStart(2, '0');
    return `${f.getFullYear()}-${dos(f.getMonth() + 1)}-${dos(f.getDate())}`;
}
