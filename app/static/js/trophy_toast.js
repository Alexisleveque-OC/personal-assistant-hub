// Toast « Trophée débloqué » : contenu déduit de la réponse d'Otis (`data.trophees_debloques`), sans DOM.

export function trophyToast(response) {
  const trophies = (response && response.data && response.data.trophees_debloques) || [];
  if (!Array.isArray(trophies) || trophies.length === 0) return null;
  if (trophies.length === 1) {
    const [trophy] = trophies;
    return { title: "🏆 Trophée débloqué", message: `${trophy.title} : ${trophy.description}` };
  }
  return { title: `🏆 ${trophies.length} trophées débloqués`, message: trophies.map((t) => t.title).join(", ") };
}
