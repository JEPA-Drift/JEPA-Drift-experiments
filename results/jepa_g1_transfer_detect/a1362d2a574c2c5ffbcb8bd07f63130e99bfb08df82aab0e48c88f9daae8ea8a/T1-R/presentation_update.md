# Trois observations sur des poids figés

## 1. La géométrie des vues répond au coefficient

À 0,40, les 54 vues du parent satisfont la règle de diversité. Le blanchiment appris à 0,04 rend 38 vues conformes, avec la même divergence de Kullback–Leibler (KL) retenue.

Notes orateur. Rappeler les 63 refus RankMe, les 46 refus de participation et le rang huit. Expliquer le changement de coordonnées et séparer les trois mesures. Environ trois minutes.

---

## 2. Le transfert dépend du lecteur sur les masques inédits

Score moyen à 0,40 sur les 32 masques inédits par panneau · T1-R.

| reader | mean | min | max |
| --- | --- | --- | --- |
| LEARNED | 0,5271 | 0,4978 | 0,5886 |
| MASK_INTERP | 0,5184 | 0,4667 | 0,5995 |
| MASK_PERM_INTERP | 0,5124 | 0,4590 | 0,5947 |
| ORACLE_EVAL_ONLY | 0,6964 | 0,6738 | 0,7434 |
| PLUGIN | 0,6957 | 0,6730 | 0,7428 |
| SHARED_OLS | 0,5122 | 0,4588 | 0,5946 |

![Lecteurs et masques inédits](T1-R/readers_novel.png)

Notes orateur. Distinguer cible EMA, ancres initiales et contrôle permuté à capacité égale. Le lecteur par covariance empirique correspond à des moindres carrés sur les projections de l’échantillon d’ajustement. Rappeler le score 0,3148 à 0,5998 de la banque parent et l’oracle à 0,6023. Environ trois minutes.
