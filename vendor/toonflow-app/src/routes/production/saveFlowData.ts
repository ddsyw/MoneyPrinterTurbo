import express from "express";
import u from "@/utils";
import { z } from "zod";
import { success } from "@/lib/responseFormat";
import { validateFields } from "@/middleware/middleware";
const router = express.Router();
import { flowDataSchema } from "@/agents/productionAgent/tools";

export default router.post(
  "/",
  validateFields({
    projectId: z.number(),
    episodesId: z.number(),
    data: z.any(),
  }),
  async (req, res) => {
    const {
      data,
      projectId,
      episodesId,
    }: {
      data: z.infer<typeof flowDataSchema>;
      projectId: number;
      episodesId: number;
    } = req.body;
    const sqlData = await u.db("o_agentWorkData").where("projectId", String(projectId)).andWhere("episodesId", String(episodesId)).first();
    if (data.storyboard && data.storyboard.length) {
      const filterDatas = data?.storyboard.filter((i) => !i.id);
      if (!filterDatas.length) {
        try {
          await Promise.all(
            data.storyboard
              .filter((i) => i.id)
              .map(async (i, index) => {
                await u.db("o_storyboard").where("id", i.id).update({
                  index: index,
                });
              }),
          );
        } catch (error) {
          console.error("更新分镜排序失败", error);
        }
      }
    }

    // Guard: only block true junk/placeholder wipes — never block real table rewrites.
    // Progressive stream saves may be shorter; accept if content looks like a real storyboard table.
    if (sqlData?.data) {
      try {
        const prev = JSON.parse(sqlData.data as string) as Record<string, unknown>;
        const prevTable = typeof prev.storyboardTable === "string" ? prev.storyboardTable : "";
        const nextTable = typeof data.storyboardTable === "string" ? data.storyboardTable : "";
        const prevLen = prevTable.trim().length;
        const nextLen = nextTable.trim().length;
        const trimmed = nextTable.trim();
        const looksLikeTable =
          /##\s*场\d+/.test(nextTable) ||
          nextTable.includes("| 镜头 |") ||
          nextTable.includes("| 序号 |") ||
          nextTable.includes("| 序 |") ||
          nextTable.includes("引用资产") ||
          nextTable.includes("<storyboard");
        const isPlaceholder =
          nextLen === 0 ||
          trimmed === "..." ||
          trimmed === "." ||
          trimmed === "null" ||
          trimmed === "undefined" ||
          /^\.+\.?$/.test(trimmed);
        // Only refuse if next is placeholder OR tiny non-table while prev had real content
        const refuse =
          prevLen >= 80 &&
          (isPlaceholder || (!looksLikeTable && nextLen < 120) || (!looksLikeTable && nextLen < Math.floor(prevLen * 0.08)));
        if (refuse) {
          console.warn(
            `[saveFlowData] refuse junk storyboardTable project=${projectId} ep=${episodesId} prevLen=${prevLen} nextLen=${nextLen} looks=${looksLikeTable}`,
          );
          data.storyboardTable = prevTable;
        }
      } catch (e) {
        console.warn("[saveFlowData] guard parse failed", e);
      }
    }

    if (!sqlData) {
      await u.db("o_agentWorkData").insert({
        projectId,
        episodesId,
        key: "productionAgent",
        data: JSON.stringify(data),
      });
    } else {
      await u
        .db("o_agentWorkData")
        .where("projectId", String(projectId))
        .where("key", "productionAgent")
        .andWhere("episodesId", String(episodesId))
        .update({
          data: JSON.stringify(data),
        });
    }
    return res.status(200).send(success());
  },
);
